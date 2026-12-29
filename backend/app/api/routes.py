import re
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from backend.app.config import get_settings
from backend.app.database.session import get_db
from backend.app.models.models import (
    AppSetting,
    Article,
    ArticleSource,
    Category,
    RefreshRun,
    SavedArticle,
    Source,
)
from backend.app.schemas.schemas import (
    ArticleListResponse,
    ArticleOut,
    BookmarkCreate,
    BookmarkOut,
    CategoryOut,
    HealthOut,
    RefreshResponse,
    SettingsOut,
    SettingsUpdate,
    SourceCreate,
    SourceOut,
    SourceTestResponse,
    SourceUpdate,
    StatsOut,
)
from backend.app.services.feed_collector import verify_and_test_source
from backend.app.services.scheduler import (
    is_refresh_running,
    reschedule_refresh,
    run_refresh_cycle,
)
from backend.app.services.security import UnsafeURLError, validate_outbound_url


router = APIRouter(prefix="/api", tags=["Daily Digest API"])

_last_manual_refresh_ts: float = 0.0


def _slugify_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:64] or "source"


def _saved_url_set(db: Session) -> set[str]:
    rows = db.execute(select(SavedArticle.canonical_url)).scalars().all()
    return set(rows)


def _article_to_out(article: Article, saved_urls: set[str]) -> ArticleOut:
    also_seen = [
        assoc.source.name
        for assoc in article.source_associations
        if assoc.source is not None and assoc.source_id != article.source_id
    ]
    return ArticleOut(
        id=article.id,
        source_id=article.source_id,
        category_id=article.category_id,
        category_name=article.category.name if article.category else "",
        source_type=article.source.source_type if article.source else "editorial",
        homepage_url=article.source.homepage_url if article.source else "",
        title=article.title,
        original_url=article.original_url,
        canonical_url=article.canonical_url,
        description=article.description,
        excerpt=article.excerpt,
        guid=article.guid,
        publisher_name=article.publisher_name,
        also_seen_in=also_seen,
        published_at=article.published_at,
        fetched_at=article.fetched_at,
        is_saved=article.canonical_url in saved_urls,
    )


def _source_to_out(source: Source, article_count: int = 0) -> SourceOut:
    return SourceOut(
        id=source.id,
        name=source.name,
        homepage_url=source.homepage_url,
        feed_url=source.feed_url,
        category_id=source.category_id,
        category_name=source.category.name if source.category else "",
        feed_type=source.feed_type,
        source_type=source.source_type,
        language=source.language,
        country=source.country,
        enabled=source.enabled,
        status=source.status,
        last_fetched_at=source.last_fetched_at,
        last_successful_fetch_at=source.last_successful_fetch_at,
        last_verified_at=source.last_verified_at,
        last_http_status=source.last_http_status,
        last_error=source.last_error,
        notes=source.notes,
        article_count=article_count,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


@router.get("/health", response_model=HealthOut)
def get_health(db: Session = Depends(get_db)):
    settings = get_settings()
    db.execute(select(1))
    return HealthOut(
        status="ok",
        app_name=settings.app_name,
        database="connected",
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    categories = db.execute(select(Category).order_by(Category.sort_order, Category.name)).scalars().all()
    article_counts = dict(
        db.execute(select(Article.category_id, func.count(Article.id)).group_by(Article.category_id)).all()
    )
    active_source_counts = dict(
        db.execute(
            select(Source.category_id, func.count(Source.id))
            .where(Source.enabled.is_(True), Source.status == "active")
            .group_by(Source.category_id)
        ).all()
    )
    return [
        CategoryOut(
            id=c.id,
            name=c.name,
            description=c.description,
            sort_order=c.sort_order,
            article_count=article_counts.get(c.id, 0),
            active_source_count=active_source_counts.get(c.id, 0),
        )
        for c in categories
    ]


@router.get("/articles/search", response_model=ArticleListResponse)
def search_articles(
    q: str = Query(default="", max_length=200),
    category_id: str | None = Query(default=None),
    sort: str = Query(default="newest", pattern="^(newest|oldest)$"),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    term = q.strip()
    stmt = (
        select(Article)
        .join(Category, Article.category_id == Category.id)
        .options(
            joinedload(Article.category),
            joinedload(Article.source),
            joinedload(Article.source_associations).joinedload(ArticleSource.source),
        )
    )
    count_stmt = select(func.count(Article.id)).join(Category, Article.category_id == Category.id)

    if category_id and category_id != "all":
        stmt = stmt.where(Article.category_id == category_id)
        count_stmt = count_stmt.where(Article.category_id == category_id)

    if term:
        pattern = f"%{term}%"
        search_filter = or_(
            Article.title.ilike(pattern),
            Article.description.ilike(pattern),
            Article.publisher_name.ilike(pattern),
            Category.name.ilike(pattern),
        )
        stmt = stmt.where(search_filter)
        count_stmt = count_stmt.where(search_filter)

    order_expr = (
        desc(func.coalesce(Article.published_at, Article.fetched_at))
        if sort == "newest"
        else func.coalesce(Article.published_at, Article.fetched_at)
    )
    total = db.execute(count_stmt).scalar_one()
    articles = db.execute(stmt.order_by(order_expr, desc(Article.id)).limit(limit).offset(offset)).unique().scalars().all()
    saved_urls = _saved_url_set(db)

    return ArticleListResponse(
        items=[_article_to_out(a, saved_urls) for a in articles],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/articles", response_model=ArticleListResponse)
def list_articles(
    category_id: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    sort: str = Query(default="newest", pattern="^(newest|oldest)$"),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Article)
        .join(Source, Article.source_id == Source.id)
        .options(
            joinedload(Article.category),
            joinedload(Article.source),
            joinedload(Article.source_associations).joinedload(ArticleSource.source),
        )
        .where(Source.enabled.is_(True))
    )
    count_stmt = select(func.count(Article.id)).join(Source, Article.source_id == Source.id).where(Source.enabled.is_(True))

    if category_id and category_id != "all":
        stmt = stmt.where(Article.category_id == category_id)
        count_stmt = count_stmt.where(Article.category_id == category_id)
    if source_id:
        stmt = stmt.where(Article.source_id == source_id)
        count_stmt = count_stmt.where(Article.source_id == source_id)
    if source_type and source_type != "all":
        stmt = stmt.where(Source.source_type == source_type)
        count_stmt = count_stmt.where(Source.source_type == source_type)

    order_expr = (
        desc(func.coalesce(Article.published_at, Article.fetched_at))
        if sort == "newest"
        else func.coalesce(Article.published_at, Article.fetched_at)
    )
    total = db.execute(count_stmt).scalar_one()
    articles = db.execute(stmt.order_by(order_expr, desc(Article.id)).limit(limit).offset(offset)).unique().scalars().all()
    saved_urls = _saved_url_set(db)

    return ArticleListResponse(
        items=[_article_to_out(a, saved_urls) for a in articles],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/articles/{article_id}", response_model=ArticleOut)
def get_article(article_id: int, db: Session = Depends(get_db)):
    article = (
        db.execute(
            select(Article)
            .where(Article.id == article_id)
            .options(
                joinedload(Article.category),
                joinedload(Article.source),
                joinedload(Article.source_associations).joinedload(ArticleSource.source),
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if not article:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")
    saved_urls = _saved_url_set(db)
    return _article_to_out(article, saved_urls)


@router.get("/sources", response_model=list[SourceOut])
def list_sources(
    category_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
):
    stmt = select(Source).options(joinedload(Source.category)).order_by(Source.name)
    if category_id and category_id != "all":
        stmt = stmt.where(Source.category_id == category_id)
    if status_filter and status_filter != "all":
        stmt = stmt.where(Source.status == status_filter)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Source.name.ilike(pattern), Source.feed_url.ilike(pattern), Source.notes.ilike(pattern)))

    sources = db.execute(stmt).scalars().all()
    counts = dict(db.execute(select(Article.source_id, func.count(Article.id)).group_by(Article.source_id)).all())
    return [_source_to_out(s, counts.get(s.id, 0)) for s in sources]


@router.post("/sources", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def create_source(payload: SourceCreate, db: Session = Depends(get_db)):
    category = db.get(Category, payload.category_id)
    if not category:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category_id.")

    if payload.homepage_url.strip():
        try:
            validate_outbound_url(payload.homepage_url, resolve_dns=False)
        except UnsafeURLError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid homepage URL: {exc}")

    feed_url = payload.feed_url.strip()
    if feed_url:
        try:
            validate_outbound_url(feed_url, resolve_dns=True)
        except UnsafeURLError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid feed URL: {exc}")

    base_id = _slugify_id(payload.id or payload.name)
    candidate_id = base_id
    counter = 2
    while db.get(Source, candidate_id) is not None:
        candidate_id = f"{base_id[:58]}-{counter}"
        counter += 1

    # New sources are never marked active until tested
    source = Source(
        id=candidate_id,
        name=payload.name.strip(),
        homepage_url=payload.homepage_url.strip(),
        feed_url=feed_url,
        category_id=payload.category_id,
        feed_type=payload.feed_type,
        source_type=payload.source_type,
        language=payload.language.strip() or "en",
        country=payload.country.strip().upper(),
        enabled=False,
        status="unverified",
        notes=payload.notes.strip(),
    )
    db.add(source)
    db.commit()
    db.refresh(source)

    # If caller requested enabled=True and supplied a feed_url, verify first before activating
    if payload.enabled and feed_url:
        test_res = verify_and_test_source(db, source)
        if test_res.ok:
            source.enabled = True
            source.status = "active"
            db.commit()
            db.refresh(source)

    source_with_cat = db.execute(select(Source).options(joinedload(Source.category)).where(Source.id == source.id)).scalar_one()
    return _source_to_out(source_with_cat, 0)


@router.put("/sources/{source_id}", response_model=SourceOut)
def update_source(source_id: str, payload: SourceUpdate, db: Session = Depends(get_db)):
    source = db.execute(select(Source).options(joinedload(Source.category)).where(Source.id == source_id)).scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")

    if payload.category_id is not None:
        if not db.get(Category, payload.category_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid category_id.")
        source.category_id = payload.category_id

    if payload.homepage_url is not None:
        hp = payload.homepage_url.strip()
        if hp:
            try:
                validate_outbound_url(hp, resolve_dns=False)
            except UnsafeURLError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid homepage URL: {exc}")
        source.homepage_url = hp

    feed_url_changed = False
    if payload.feed_url is not None:
        new_feed = payload.feed_url.strip()
        if new_feed:
            try:
                validate_outbound_url(new_feed, resolve_dns=True)
            except UnsafeURLError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid feed URL: {exc}")
        if new_feed != source.feed_url:
            feed_url_changed = True
            source.feed_url = new_feed
            source.etag = None
            source.last_modified = None
            source.status = "unverified"
            source.last_error = None

    if payload.name is not None:
        source.name = payload.name.strip()
    if payload.feed_type is not None:
        source.feed_type = payload.feed_type
    if payload.source_type is not None:
        source.source_type = payload.source_type
    if payload.language is not None:
        source.language = payload.language.strip() or "en"
    if payload.country is not None:
        source.country = payload.country.strip().upper()
    if payload.notes is not None:
        source.notes = payload.notes.strip()

    if payload.enabled is not None:
        if payload.enabled:
            if not source.feed_url:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot enable a source without a verified RSS/Atom feed URL.",
                )
            if source.status in ("unverified", "error") or feed_url_changed:
                test_res = verify_and_test_source(db, source)
                if not test_res.ok:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Feed verification failed: {test_res.diagnostic}",
                    )
            source.enabled = True
            source.status = "active"
        else:
            source.enabled = False
            if source.status == "active":
                source.status = "disabled"

    db.commit()
    db.refresh(source)
    article_count = db.execute(select(func.count(Article.id)).where(Article.source_id == source.id)).scalar_one()
    source_with_cat = db.execute(select(Source).options(joinedload(Source.category)).where(Source.id == source.id)).scalar_one()
    return _source_to_out(source_with_cat, article_count)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: str, db: Session = Depends(get_db)):
    source = db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")
    db.delete(source)
    db.commit()
    return None


@router.post("/sources/{source_id}/test", response_model=SourceTestResponse)
def test_source(source_id: str, db: Session = Depends(get_db)):
    source = db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")
    return verify_and_test_source(db, source)


@router.post("/refresh", response_model=RefreshResponse)
def trigger_refresh(source_id: str | None = Query(default=None)):
    global _last_manual_refresh_ts
    settings = get_settings()
    now_mono = time.monotonic()

    if is_refresh_running():
        return RefreshResponse(
            status="already_running",
            trigger="manual",
            summary="A refresh job is already in progress.",
        )

    if source_id is None and (now_mono - _last_manual_refresh_ts) < settings.refresh_cooldown_seconds:
        remaining = int(settings.refresh_cooldown_seconds - (now_mono - _last_manual_refresh_ts)) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {remaining}s before triggering another full refresh.",
        )

    if source_id is None:
        _last_manual_refresh_ts = now_mono

    return run_refresh_cycle(trigger="manual", source_id=source_id)


@router.get("/stats", response_model=StatsOut)
def get_stats(db: Session = Depends(get_db)):
    total_articles = db.execute(select(func.count(Article.id))).scalar_one()
    total_saved = db.execute(select(func.count(SavedArticle.id))).scalar_one()
    total_sources = db.execute(select(func.count(Source.id))).scalar_one()
    active_sources = db.execute(select(func.count(Source.id)).where(Source.status == "active", Source.enabled.is_(True))).scalar_one()
    error_sources = db.execute(select(func.count(Source.id)).where(Source.status == "error")).scalar_one()
    unverified_sources = db.execute(select(func.count(Source.id)).where(Source.status == "unverified")).scalar_one()
    disabled_sources = db.execute(select(func.count(Source.id)).where(Source.status == "disabled")).scalar_one()

    last_run = db.execute(select(RefreshRun).order_by(desc(RefreshRun.id)).limit(1)).scalar_one_or_none()
    return StatsOut(
        total_articles=total_articles,
        total_saved=total_saved,
        total_sources=total_sources,
        active_sources=active_sources,
        error_sources=error_sources,
        unverified_sources=unverified_sources,
        disabled_sources=disabled_sources,
        last_refresh_at=last_run.finished_at or last_run.started_at if last_run else None,
        last_refresh_status=last_run.status if last_run else None,
        is_refreshing=is_refresh_running(),
    )


@router.get("/settings", response_model=SettingsOut)
def get_app_settings(db: Session = Depends(get_db)):
    setting = db.get(AppSetting, 1)
    if not setting:
        setting = AppSetting(id=1)
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting


@router.put("/settings", response_model=SettingsOut)
def update_app_settings(payload: SettingsUpdate, db: Session = Depends(get_db)):
    setting = db.get(AppSetting, 1)
    if not setting:
        setting = AppSetting(id=1)
        db.add(setting)
        db.flush()

    interval_changed = False
    if payload.user_name is not None:
        setting.user_name = payload.user_name.strip()
    if payload.refresh_interval_minutes is not None and payload.refresh_interval_minutes != setting.refresh_interval_minutes:
        setting.refresh_interval_minutes = payload.refresh_interval_minutes
        interval_changed = True
    if payload.default_sort is not None:
        setting.default_sort = payload.default_sort
    if payload.date_format is not None:
        setting.date_format = payload.date_format
    if payload.default_category is not None:
        if payload.default_category != "all" and not db.get(Category, payload.default_category):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid default_category.")
        setting.default_category = payload.default_category
    if payload.article_opening_behavior is not None:
        setting.article_opening_behavior = payload.article_opening_behavior
    if payload.excerpt_style is not None:
        setting.excerpt_style = payload.excerpt_style

    db.commit()
    db.refresh(setting)

    if interval_changed:
        reschedule_refresh(setting.refresh_interval_minutes)

    return setting


@router.get("/bookmarks", response_model=list[BookmarkOut])
def list_bookmarks(
    q: str | None = Query(default=None, max_length=200),
    category_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(SavedArticle).order_by(desc(SavedArticle.saved_at))
    if category_id and category_id != "all":
        stmt = stmt.where(SavedArticle.category_id == category_id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                SavedArticle.title.ilike(pattern),
                SavedArticle.description.ilike(pattern),
                SavedArticle.publisher_name.ilike(pattern),
                SavedArticle.category_name.ilike(pattern),
            )
        )
    return db.execute(stmt).scalars().all()


@router.post("/bookmarks", response_model=BookmarkOut, status_code=status.HTTP_201_CREATED)
def save_bookmark(payload: BookmarkCreate, db: Session = Depends(get_db)):
    article = (
        db.execute(
            select(Article).options(joinedload(Article.category)).where(Article.id == payload.article_id)
        )
        .scalar_one_or_none()
    )
    if not article:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")

    existing = db.execute(
        select(SavedArticle).where(SavedArticle.canonical_url == article.canonical_url)
    ).scalar_one_or_none()
    if existing:
        return existing

    bookmark = SavedArticle(
        article_id=article.id,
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
    db.add(bookmark)
    db.commit()
    db.refresh(bookmark)
    return bookmark


@router.delete("/bookmarks/by-article/{article_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark_by_article(article_id: int, db: Session = Depends(get_db)):
    article = db.get(Article, article_id)
    stmt = select(SavedArticle).where(SavedArticle.article_id == article_id)
    if article:
        stmt = select(SavedArticle).where(
            or_(SavedArticle.article_id == article_id, SavedArticle.canonical_url == article.canonical_url)
        )
    bookmark = db.execute(stmt).scalar_one_or_none()
    if not bookmark:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bookmark not found.")
    db.delete(bookmark)
    db.commit()
    return None


@router.delete("/bookmarks/{bookmark_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark(bookmark_id: int, db: Session = Depends(get_db)):
    bookmark = db.get(SavedArticle, bookmark_id)
    if not bookmark:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bookmark not found.")
    db.delete(bookmark)
    db.commit()
    return None
