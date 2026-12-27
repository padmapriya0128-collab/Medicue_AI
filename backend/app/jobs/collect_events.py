"""Idempotent CLI job for scheduled India-wide healthcare event collection.

Usage (from backend/):
    python -m app.jobs.collect_events
    python -m app.jobs.collect_events --force

Safe to run repeatedly (for example twice daily via Windows Task Scheduler or
cron) without inserting duplicate events or running duplicate schedulers across
multiple Uvicorn workers.
"""

from __future__ import annotations

import argparse
import asyncio
import logging

from app.core.database import AsyncSessionLocal
from app.services.event_discovery.collector import collect_all_enabled_sources

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _run(force: bool) -> None:
    async with AsyncSessionLocal() as session:
        runs = await collect_all_enabled_sources(session, bypass_cache=force)
        for run in runs:
            logger.info(
                "run_id=%s status=%s found=%d created=%d updated=%d skipped=%d error=%s",
                run.id,
                run.status,
                run.events_found,
                run.events_created,
                run.events_updated,
                run.events_skipped,
                run.error_message or "none",
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect permitted public healthcare events.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass ETag/Last-Modified conditional headers and re-parse enabled sources.",
    )
    args = parser.parse_args()
    asyncio.run(_run(force=args.force))


if __name__ == "__main__":
    main()
