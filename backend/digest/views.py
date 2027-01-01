import logging
import mimetypes
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.db.models import Count, Q
from django.db.models.functions import Coalesce
from django.http import FileResponse, Http404, HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from digest.models import AppSetting, Article, Category, RefreshRun, SavedArticle, Source
from digest.serializers import (
    BookmarkCreateSerializer,
    BookmarkOutSerializer,
    CategorySerializer,
    SettingsOutSerializer,
    SettingsUpdateSerializer,
    SourceCreateSerializer,
    SourceOutSerializer,
    SourceUpdateSerializer,
    serialize_article,
)
from digest.services.feed_collector import verify_and_test_source
from digest.services.scheduler import is_refresh_running, reschedule_refresh, run_refresh_cycle
from digest.services.security import UnsafeURLError, validate_outbound_url


logger = logging.getLogger("daily_digest.api")
_last_manual_refresh_ts: float = 0.0

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("video/mp4", ".mp4")


def safe_api_exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is not None:
        return response
    logger.exception("Unhandled API error in %s", context.get("view"))
    return Response(
        {"detail": "An internal server error occurred."},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


def _slugify_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:64] or "source"


def _saved_url_set() -> set[str]:
    return set(SavedArticle.objects.values_list("canonical_url", flat=True))


def _parse_int(value: str | None, default: int, minimum: int, maximum: int) -> int:
    if value is None or value == "":
        return default
    try:
        parsed = int(value)
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


# ---------- Frontend & Asset Views ----------

def serve_index(request):
    index_path = Path(settings.FRONTEND_DIR) / "index.html"
    if not index_path.exists():
        raise Http404("Frontend index.html not found.")
    return HttpResponse(index_path.read_bytes(), content_type="text/html; charset=utf-8")


def serve_favicon(request):
    fav_path = Path(settings.FRONTEND_DIR) / "assets" / "favicon.svg"
    if not fav_path.exists():
        raise Http404("Favicon not found.")
    return HttpResponse(fav_path.read_bytes(), content_type="image/svg+xml")


def serve_frontend_asset(request, subpath: str):
    frontend_root = Path(settings.FRONTEND_DIR).resolve()
    target = (frontend_root / subpath).resolve()
    if not target.is_relative_to(frontend_root) or not target.is_file():
        raise Http404("Asset not found.")

    content_type, _ = mimetypes.guess_type(str(target))
    content_type = content_type or "application/octet-stream"
    file_size = target.stat().st_size

    range_header = request.headers.get("Range")
    if range_header and range_header.startswith("bytes="):
        byte_range = range_header.replace("bytes=", "", 1).strip()
        parts = byte_range.split("-", 1)
        try:
            start = int(parts[0]) if parts[0] else 0
            end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
        except ValueError:
            start, end = 0, file_size - 1
        end = min(end, file_size - 1)
        if start <= end < file_size:
            length = end - start + 1
            with open(target, "rb") as fh:
                fh.seek(start)
                data = fh.read(length)
            resp = HttpResponse(data, status=206, content_type=content_type)
            resp["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            resp["Accept-Ranges"] = "bytes"
            resp["Content-Length"] = str(length)
            return resp

    resp = HttpResponse(target.read_bytes(), content_type=content_type)
    resp["Accept-Ranges"] = "bytes"
    resp["Content-Length"] = str(file_size)
    return resp


# ---------- REST API Views ----------

@api_view(["GET"])
def health_view(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return Response(
        {
            "status": "ok",
            "app_name": settings.APP_NAME,
            "database": "connected",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


@api_view(["GET"])
def categories_view(request):
    categories = Category.objects.annotate(
        article_count=Count("articles", distinct=True),
        active_source_count=Count(
            "sources",
            filter=Q(sources__enabled=True, sources__status="active"),
            distinct=True,
        ),
    ).order_by("sort_order", "name")
    serializer = CategorySerializer(categories, many=True)
    return Response(serializer.data)


@api_view(["GET"])
def articles_list_view(request):
    category_id = request.query_params.get("category_id")
    source_id = request.query_params.get("source_id")
    source_type = request.query_params.get("source_type")
    sort = request.query_params.get("sort", "newest")
    if sort not in ("newest", "oldest"):
        sort = "newest"
    limit = _parse_int(request.query_params.get("limit"), 40, 1, 100)
    offset = _parse_int(request.query_params.get("offset"), 0, 0, 100000)

    qs = (
        Article.objects.select_related("category", "source")
        .prefetch_related("source_associations__source")
        .filter(source__enabled=True)
    )
    if category_id and category_id != "all":
        qs = qs.filter(category_id=category_id)
    if source_id:
        qs = qs.filter(source_id=source_id)
    if source_type and source_type != "all":
        qs = qs.filter(source__source_type=source_type)

    qs = qs.annotate(effective_date=Coalesce("published_at", "fetched_at"))
    order_fields = ("-effective_date", "-id") if sort == "newest" else ("effective_date", "-id")
    total = qs.count()
    items = list(qs.order_by(*order_fields)[offset : offset + limit])
    saved_urls = _saved_url_set()

    return Response(
        {
            "items": [serialize_article(a, saved_urls) for a in items],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@api_view(["GET"])
def articles_search_view(request):
    q = (request.query_params.get("q") or "").strip()[:200]
    category_id = request.query_params.get("category_id")
    sort = request.query_params.get("sort", "newest")
    if sort not in ("newest", "oldest"):
        sort = "newest"
    limit = _parse_int(request.query_params.get("limit"), 40, 1, 100)
    offset = _parse_int(request.query_params.get("offset"), 0, 0, 100000)

    qs = Article.objects.select_related("category", "source").prefetch_related("source_associations__source")
    if category_id and category_id != "all":
        qs = qs.filter(category_id=category_id)
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(publisher_name__icontains=q)
            | Q(category__name__icontains=q)
        )

    qs = qs.annotate(effective_date=Coalesce("published_at", "fetched_at"))
    order_fields = ("-effective_date", "-id") if sort == "newest" else ("effective_date", "-id")
    total = qs.count()
    items = list(qs.order_by(*order_fields)[offset : offset + limit])
    saved_urls = _saved_url_set()

    return Response(
        {
            "items": [serialize_article(a, saved_urls) for a in items],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    )


@api_view(["GET"])
def article_detail_view(request, article_id: int):
    article = (
        Article.objects.select_related("category", "source")
        .prefetch_related("source_associations__source")
        .filter(id=article_id)
        .first()
    )
    if not article:
        return Response({"detail": "Article not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(serialize_article(article, _saved_url_set()))


@api_view(["GET", "POST"])
def sources_list_create_view(request):
    if request.method == "GET":
        category_id = request.query_params.get("category_id")
        status_filter = request.query_params.get("status")
        q = (request.query_params.get("q") or "").strip()[:120]

        qs = Source.objects.select_related("category").annotate(article_count=Count("articles")).order_by("name")
        if category_id and category_id != "all":
            qs = qs.filter(category_id=category_id)
        if status_filter and status_filter != "all":
            qs = qs.filter(status=status_filter)
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(feed_url__icontains=q) | Q(notes__icontains=q))
        return Response(SourceOutSerializer(qs, many=True).data)

    serializer = SourceCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    category = Category.objects.filter(id=data["category_id"]).first()
    if not category:
        return Response({"detail": "Invalid category_id."}, status=status.HTTP_400_BAD_REQUEST)

    homepage_url = data.get("homepage_url", "").strip()
    if homepage_url:
        try:
            validate_outbound_url(homepage_url, resolve_dns=False)
        except UnsafeURLError as exc:
            return Response({"detail": f"Invalid homepage URL: {exc}"}, status=status.HTTP_400_BAD_REQUEST)

    feed_url = data.get("feed_url", "").strip()
    if feed_url:
        try:
            validate_outbound_url(feed_url, resolve_dns=True)
        except UnsafeURLError as exc:
            return Response({"detail": f"Invalid feed URL: {exc}"}, status=status.HTTP_400_BAD_REQUEST)

    base_id = _slugify_id(data.get("id") or data["name"])
    candidate_id = base_id
    counter = 2
    while Source.objects.filter(id=candidate_id).exists():
        candidate_id = f"{base_id[:58]}-{counter}"
        counter += 1

    source = Source.objects.create(
        id=candidate_id,
        name=data["name"].strip(),
        homepage_url=homepage_url,
        feed_url=feed_url,
        category=category,
        feed_type=data.get("feed_type", "rss"),
        source_type=data.get("source_type", "editorial"),
        language=data.get("language", "en").strip() or "en",
        country=data.get("country", "").strip().upper(),
        enabled=False,
        status="unverified",
        notes=data.get("notes", "").strip(),
    )

    if data.get("enabled") and feed_url:
        test_res = verify_and_test_source(source)
        if test_res["ok"]:
            source.enabled = True
            source.status = "active"
            source.save()

    source_out = Source.objects.select_related("category").annotate(article_count=Count("articles")).get(id=source.id)
    return Response(SourceOutSerializer(source_out).data, status=status.HTTP_201_CREATED)


@api_view(["PUT", "DELETE"])
def source_detail_view(request, source_id: str):
    source = Source.objects.select_related("category").filter(id=source_id).first()
    if not source:
        return Response({"detail": "Source not found."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "DELETE":
        source.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = SourceUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    if "category_id" in data:
        cat = Category.objects.filter(id=data["category_id"]).first()
        if not cat:
            return Response({"detail": "Invalid category_id."}, status=status.HTTP_400_BAD_REQUEST)
        source.category = cat

    if "homepage_url" in data:
        hp = data["homepage_url"].strip()
        if hp:
            try:
                validate_outbound_url(hp, resolve_dns=False)
            except UnsafeURLError as exc:
                return Response({"detail": f"Invalid homepage URL: {exc}"}, status=status.HTTP_400_BAD_REQUEST)
        source.homepage_url = hp

    feed_url_changed = False
    if "feed_url" in data:
        new_feed = data["feed_url"].strip()
        if new_feed:
            try:
                validate_outbound_url(new_feed, resolve_dns=True)
            except UnsafeURLError as exc:
                return Response({"detail": f"Invalid feed URL: {exc}"}, status=status.HTTP_400_BAD_REQUEST)
        if new_feed != source.feed_url:
            feed_url_changed = True
            source.feed_url = new_feed
            source.etag = None
            source.last_modified = None
            source.status = "unverified"
            source.last_error = None

    if "name" in data:
        source.name = data["name"].strip()
    if "feed_type" in data:
        source.feed_type = data["feed_type"]
    if "source_type" in data:
        source.source_type = data["source_type"]
    if "language" in data:
        source.language = data["language"].strip() or "en"
    if "country" in data:
        source.country = data["country"].strip().upper()
    if "notes" in data:
        source.notes = data["notes"].strip()

    if "enabled" in data:
        if data["enabled"]:
            if not source.feed_url:
                return Response(
                    {"detail": "Cannot enable a source without a verified RSS/Atom feed URL."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if source.status in ("unverified", "error") or feed_url_changed:
                test_res = verify_and_test_source(source)
                if not test_res["ok"]:
                    return Response(
                        {"detail": f"Feed verification failed: {test_res['diagnostic']}"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            source.enabled = True
            source.status = "active"
        else:
            source.enabled = False
            if source.status == "active":
                source.status = "disabled"

    source.save()
    source_out = Source.objects.select_related("category").annotate(article_count=Count("articles")).get(id=source.id)
    return Response(SourceOutSerializer(source_out).data)


@api_view(["POST"])
def source_test_view(request, source_id: str):
    source = Source.objects.filter(id=source_id).first()
    if not source:
        return Response({"detail": "Source not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(verify_and_test_source(source))


@api_view(["POST"])
def refresh_view(request):
    global _last_manual_refresh_ts
    source_id = request.query_params.get("source_id")
    now_mono = time.monotonic()

    if is_refresh_running():
        return Response(
            {
                "status": "already_running",
                "trigger": "manual",
                "sources_checked": 0,
                "articles_added": 0,
                "errors_count": 0,
                "summary": "A refresh job is already in progress.",
                "started_at": None,
                "finished_at": None,
            }
        )

    if source_id is None and (now_mono - _last_manual_refresh_ts) < settings.REFRESH_COOLDOWN_SECONDS:
        remaining = int(settings.REFRESH_COOLDOWN_SECONDS - (now_mono - _last_manual_refresh_ts)) + 1
        return Response(
            {"detail": f"Please wait {remaining}s before triggering another full refresh."},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    if source_id is None:
        _last_manual_refresh_ts = now_mono

    return Response(run_refresh_cycle(trigger="manual", source_id=source_id))


@api_view(["GET"])
def stats_view(request):
    last_run = RefreshRun.objects.order_by("-id").first()
    last_refresh_at = None
    if last_run:
        dt = last_run.finished_at or last_run.started_at
        last_refresh_at = dt.isoformat() if dt else None

    return Response(
        {
            "total_articles": Article.objects.count(),
            "total_saved": SavedArticle.objects.count(),
            "total_sources": Source.objects.count(),
            "active_sources": Source.objects.filter(status="active", enabled=True).count(),
            "error_sources": Source.objects.filter(status="error").count(),
            "unverified_sources": Source.objects.filter(status="unverified").count(),
            "disabled_sources": Source.objects.filter(status="disabled").count(),
            "last_refresh_at": last_refresh_at,
            "last_refresh_status": last_run.status if last_run else None,
            "is_refreshing": is_refresh_running(),
        }
    )


@api_view(["GET", "PUT"])
def settings_view(request):
    setting, _ = AppSetting.objects.get_or_create(
        id=1,
        defaults={
            "user_name": "",
            "refresh_interval_minutes": settings.DEFAULT_REFRESH_INTERVAL_MINUTES,
        },
    )

    if request.method == "GET":
        return Response(SettingsOutSerializer(setting).data)

    serializer = SettingsUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    interval_changed = False
    if "user_name" in data:
        setting.user_name = data["user_name"].strip()
    if "refresh_interval_minutes" in data and data["refresh_interval_minutes"] != setting.refresh_interval_minutes:
        setting.refresh_interval_minutes = data["refresh_interval_minutes"]
        interval_changed = True
    if "default_sort" in data:
        setting.default_sort = data["default_sort"]
    if "date_format" in data:
        setting.date_format = data["date_format"]
    if "default_category" in data:
        dc = data["default_category"]
        if dc != "all" and not Category.objects.filter(id=dc).exists():
            return Response({"detail": "Invalid default_category."}, status=status.HTTP_400_BAD_REQUEST)
        setting.default_category = dc
    if "article_opening_behavior" in data:
        setting.article_opening_behavior = data["article_opening_behavior"]
    if "excerpt_style" in data:
        setting.excerpt_style = data["excerpt_style"]

    setting.save()

    if interval_changed:
        reschedule_refresh(setting.refresh_interval_minutes)

    return Response(SettingsOutSerializer(setting).data)


@api_view(["GET", "POST"])
def bookmarks_list_create_view(request):
    if request.method == "GET":
        q = (request.query_params.get("q") or "").strip()[:200]
        category_id = request.query_params.get("category_id")

        qs = SavedArticle.objects.select_related("article").order_by("-saved_at")
        if category_id and category_id != "all":
            qs = qs.filter(category_id=category_id)
        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(description__icontains=q)
                | Q(publisher_name__icontains=q)
                | Q(category_name__icontains=q)
            )
        return Response(BookmarkOutSerializer(qs, many=True).data)

    serializer = BookmarkCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    article_id = serializer.validated_data["article_id"]

    article = Article.objects.select_related("category").filter(id=article_id).first()
    if not article:
        return Response({"detail": "Article not found."}, status=status.HTTP_404_NOT_FOUND)

    existing = SavedArticle.objects.filter(canonical_url=article.canonical_url).first()
    if existing:
        return Response(BookmarkOutSerializer(existing).data, status=status.HTTP_201_CREATED)

    bookmark = SavedArticle.objects.create(
        article=article,
        canonical_url=article.canonical_url,
        original_url=article.original_url,
        title=article.title,
        description=article.description,
        excerpt=article.excerpt,
        publisher_name=article.publisher_name,
        category_id=article.category_id,
        category_name=article.category.name if article.category else article.category_id,
        published_at=article.published_at,
    )
    return Response(BookmarkOutSerializer(bookmark).data, status=status.HTTP_201_CREATED)


@api_view(["DELETE"])
def bookmark_delete_by_article_view(request, article_id: int):
    article = Article.objects.filter(id=article_id).first()
    if article:
        bookmark = SavedArticle.objects.filter(
            Q(article_id=article_id) | Q(canonical_url=article.canonical_url)
        ).first()
    else:
        bookmark = SavedArticle.objects.filter(article_id=article_id).first()

    if not bookmark:
        return Response({"detail": "Bookmark not found."}, status=status.HTTP_404_NOT_FOUND)

    bookmark.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["DELETE"])
def bookmark_delete_view(request, bookmark_id: int):
    bookmark = SavedArticle.objects.filter(id=bookmark_id).first()
    if not bookmark:
        return Response({"detail": "Bookmark not found."}, status=status.HTTP_404_NOT_FOUND)
    bookmark.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
