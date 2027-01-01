import logging
import threading
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from digest.models import AppSetting, RefreshRun, Source
from digest.services.feed_collector import fetch_and_ingest_source


logger = logging.getLogger("daily_digest.scheduler")

_refresh_lock = threading.Lock()
_scheduler: BackgroundScheduler | None = None
_JOB_ID = "daily_digest_auto_refresh"


def is_refresh_running() -> bool:
    return _refresh_lock.locked()


def run_refresh_cycle(trigger: str = "manual", source_id: str | None = None) -> dict:
    """Execute a thread-safe refresh across enabled sources (or one source), preventing overlap."""
    if not _refresh_lock.acquire(blocking=False):
        return {
            "status": "already_running",
            "trigger": trigger,
            "sources_checked": 0,
            "articles_added": 0,
            "errors_count": 0,
            "summary": "A refresh job is already in progress. Please wait for it to finish.",
            "started_at": None,
            "finished_at": None,
        }

    started_at = datetime.now(timezone.utc)
    run_record = RefreshRun.objects.create(trigger=trigger, status="running", started_at=started_at)

    sources_checked = 0
    articles_added = 0
    errors_count = 0

    try:
        qs = Source.objects.filter(enabled=True).select_related("category").order_by("name")
        if source_id:
            qs = qs.filter(id=source_id)

        for src in qs:
            sources_checked += 1
            try:
                added, err = fetch_and_ingest_source(src)
                articles_added += added
                if err:
                    errors_count += 1
            except Exception as exc:
                logger.exception("Unexpected error refreshing source %s", src.id)
                Source.objects.filter(id=src.id).update(
                    status="error",
                    last_error=f"Collector failure: {type(exc).__name__}",
                )
                errors_count += 1

        finished_at = datetime.now(timezone.utc)
        final_status = "completed_with_errors" if errors_count > 0 else "completed"
        summary = (
            f"Checked {sources_checked} enabled source(s): "
            f"{articles_added} new article(s) added, {errors_count} error(s)."
        )

        run_record.status = final_status
        run_record.finished_at = finished_at
        run_record.sources_checked = sources_checked
        run_record.articles_added = articles_added
        run_record.errors_count = errors_count
        run_record.summary = summary
        run_record.save()

        return {
            "status": final_status,
            "trigger": trigger,
            "sources_checked": sources_checked,
            "articles_added": articles_added,
            "errors_count": errors_count,
            "summary": summary,
            "started_at": started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
        }
    finally:
        _refresh_lock.release()


def _scheduled_job():
    logger.info("Starting scheduled feed refresh cycle.")
    result = run_refresh_cycle(trigger="scheduled")
    logger.info("Scheduled refresh finished: %s", result["summary"])


def start_scheduler(interval_minutes: int | None = None) -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return

    if interval_minutes is None:
        setting = AppSetting.objects.filter(id=1).first()
        interval_minutes = setting.refresh_interval_minutes if setting else 60

    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _scheduled_job,
        "interval",
        minutes=max(10, interval_minutes),
        id=_JOB_ID,
        replace_existing=True,
        max_instances=1,
    )
    _scheduler.start()
    logger.info("APScheduler started with %d-minute refresh interval.", max(10, interval_minutes))


def reschedule_refresh(interval_minutes: int) -> None:
    if _scheduler is None or not _scheduler.running:
        return
    _scheduler.reschedule_job(
        _JOB_ID,
        trigger="interval",
        minutes=max(10, interval_minutes),
    )
    logger.info("APScheduler rescheduled to %d-minute refresh interval.", max(10, interval_minutes))


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
    _scheduler = None
