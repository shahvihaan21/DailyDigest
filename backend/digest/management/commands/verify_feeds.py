"""Django management command to verify all sources in data/sources.json and ingest feeds."""
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from digest.models import Source
from digest.services.feed_collector import fetch_and_ingest_source, verify_and_test_source
from digest.services.seed_service import seed_database


class Command(BaseCommand):
    help = "Verify all sources in data/sources.json, prune failing feeds, and ingest active feeds."

    def handle(self, *args, **options):
        seed_file = Path(settings.SOURCES_SEED_PATH)
        seed_data = json.loads(seed_file.read_text(encoding="utf-8"))
        desired_ids = {s["id"]: s for s in seed_data.get("sources", [])}

        for src in Source.objects.all():
            if src.id not in desired_ids:
                src.delete()
            else:
                cfg = desired_ids[src.id]
                src.name = cfg["name"]
                src.category_id = cfg["category_id"]
                src.homepage_url = cfg.get("homepage_url", "")
                src.feed_url = cfg.get("feed_url", "")
                src.feed_type = cfg.get("feed_type", "rss")
                src.source_type = cfg.get("source_type", "editorial")
                src.enabled = bool(cfg.get("enabled", False))
                src.notes = cfg.get("notes", "")
                src.save()

        seed_database()

        work_items = list(
            Source.objects.order_by("category_id", "name").values_list("id", "name", "category_id", "enabled")
        )
        results = []

        def _test_one(item):
            sid, name, cat_id, was_enabled = item
            close_old_connections()
            try:
                src = Source.objects.get(id=sid)
                res = verify_and_test_source(src)
                return {
                    "id": sid,
                    "name": name,
                    "category_id": cat_id,
                    "was_enabled": was_enabled,
                    "ok": res["ok"],
                    "feed_format": res["feed_format"],
                    "article_count": res["article_count"],
                    "diagnostic": res["diagnostic"],
                }
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=8) as pool:
            for fut in as_completed([pool.submit(_test_one, item) for item in work_items]):
                results.append(fut.result())

        results.sort(key=lambda r: (r["category_id"], r["name"]))
        dead_ids = {r["id"] for r in results if not r["ok"]}
        if dead_ids:
            Source.objects.filter(id__in=dead_ids).delete()

        total_ingested = 0
        for src in Source.objects.filter(enabled=True).select_related("category"):
            added, _ = fetch_and_ingest_source(src)
            total_ingested += added

        result_map = {r["id"]: r for r in results}
        cleaned_sources = []
        for entry in seed_data["sources"]:
            r = result_map.get(entry["id"])
            if not r or not r["ok"]:
                continue
            entry["enabled"] = bool(r["was_enabled"])
            entry["status"] = "active" if r["was_enabled"] else "disabled"
            if r["feed_format"]:
                entry["feed_type"] = r["feed_format"]
            cleaned_sources.append(entry)

        seed_data["sources"] = cleaned_sources
        seed_file.write_text(json.dumps(seed_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        self.stdout.write(
            self.style.SUCCESS(
                f"Verified {len(cleaned_sources)} working sources "
                f"({sum(1 for s in cleaned_sources if s['enabled'])} active), "
                f"ingested {total_ingested} articles."
            )
        )
