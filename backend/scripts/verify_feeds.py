"""Verify all sources in data/sources.json, prune dead/unconnected ones, and sync SQLite."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database.session import SessionLocal, init_db
from backend.app.models.models import Source
from backend.app.services.feed_collector import fetch_and_ingest_source, verify_and_test_source
from backend.app.services.seed_service import seed_database


def main():
    seed_file = PROJECT_ROOT / "data" / "sources.json"
    seed_data = json.loads(seed_file.read_text(encoding="utf-8"))
    desired_ids = {s["id"]: s for s in seed_data.get("sources", [])}

    init_db()
    db = SessionLocal()
    try:
        # Remove obsolete/unconnected sources no longer in data/sources.json
        existing_sources = db.execute(select(Source)).scalars().all()
        removed = []
        for src in existing_sources:
            if src.id not in desired_ids:
                removed.append(src.name)
                db.delete(src)
            else:
                # Sync updated URL/metadata from data/sources.json
                cfg = desired_ids[src.id]
                src.name = cfg["name"]
                src.category_id = cfg["category_id"]
                src.homepage_url = cfg.get("homepage_url", "")
                src.feed_url = cfg.get("feed_url", "")
                src.feed_type = cfg.get("feed_type", "rss")
                src.source_type = cfg.get("source_type", "editorial")
                src.enabled = bool(cfg.get("enabled", False))
                src.notes = cfg.get("notes", "")
        db.commit()
        seed_database(db)

        all_sources = db.execute(select(Source).order_by(Source.category_id, Source.name)).scalars().all()
        work_items = [(s.id, s.name, s.category_id, s.enabled) for s in all_sources]
    finally:
        db.close()

    results = []

    def _test_one(item):
        sid, name, cat_id, was_enabled = item
        s_db = SessionLocal()
        try:
            src = s_db.get(Source, sid)
            res = verify_and_test_source(s_db, src)
            return {
                "id": sid,
                "name": name,
                "category_id": cat_id,
                "was_enabled": was_enabled,
                "ok": res.ok,
                "feed_format": res.feed_format,
                "article_count": res.article_count,
                "diagnostic": res.diagnostic,
            }
        finally:
            s_db.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        for fut in as_completed([pool.submit(_test_one, item) for item in work_items]):
            results.append(fut.result())

    results.sort(key=lambda r: (r["category_id"], r["name"]))

    # Prune any source that failed live verification so only working/connected feeds remain
    dead_ids = {r["id"] for r in results if not r["ok"]}
    db = SessionLocal()
    try:
        for did in dead_ids:
            src = db.get(Source, did)
            if src:
                removed.append(src.name)
                db.delete(src)
        db.commit()

        active_sources = db.execute(select(Source).where(Source.enabled.is_(True))).scalars().all()
        total_ingested = 0
        for src in active_sources:
            added, _ = fetch_and_ingest_source(db, src)
            total_ingested += added
    finally:
        db.close()

    # Keep data/sources.json strictly aligned to verified working sources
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

    print("=== RE-VERIFICATION & PRUNING SUMMARY ===")
    print(f"Pruned non-working/unconnected: {len(removed)} -> {removed}")
    print(f"Verified working sources remaining: {len(cleaned_sources)}")
    print(f"Active sources: {sum(1 for s in cleaned_sources if s['enabled'])}")
    print(f"New articles ingested: {total_ingested}")
    for s in cleaned_sources:
        r = result_map[s["id"]]
        tag = "ACTIVE" if s["enabled"] else "READY "
        print(f"[{tag}] {s['category_id']} | {s['name']} ({s['feed_type']}, {r['article_count']} items)")


if __name__ == "__main__":
    main()
