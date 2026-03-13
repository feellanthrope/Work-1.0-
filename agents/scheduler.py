"""
Scheduler — Invictus AI Social Media Engine

Orchestrates the full pipeline:
  1. Trend Tracker  → fetches latest trends
  2. Content Generator → generates posts
  3. Publisher → publishes approved posts

Can be run as a cron job or with APScheduler.

Recommended schedule:
  - Trend tracking: every 4 hours
  - Post generation: every 4 hours (after trend tracking)
  - Publishing: every 1 hour (processes approved queue)
"""

import asyncio
import logging
import os
import json
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

BASE_DIR = Path(__file__).parent.parent


async def run_trend_tracking():
    """Phase 1: Collect trends."""
    from agents.trend_tracker import TrendAggregator
    logger.info("=" * 50)
    logger.info("PHASE 1: Trend Tracking")
    logger.info("=" * 50)
    aggregator = TrendAggregator()
    trends = await aggregator.run(save_to=str(BASE_DIR / "data" / "trends" / "latest.json"))
    logger.info(f"Fetched {len(trends)} trends")
    return trends


def run_content_generation(trends, top_n: int = 5, platform: str = "threads"):
    """Phase 2: Generate posts from top trends."""
    from agents.content_generator import ContentGenerator

    logger.info("=" * 50)
    logger.info("PHASE 2: Content Generation")
    logger.info("=" * 50)

    generator = ContentGenerator()
    top_trends = [
        {
            "title": t.title if hasattr(t, "title") else t["title"],
            "category": t.category if hasattr(t, "category") else t.get("category", "fitness"),
            "source": t.source if hasattr(t, "source") else t.get("source", "unknown"),
        }
        for t in trends[:top_n]
    ]

    posts = generator.generate_batch(
        trends=top_trends,
        languages=["ru", "kz"],
        platform=platform,
    )
    generator.save_posts(posts, path=str(BASE_DIR / "data" / "posts" / "pending.json"))
    logger.info(f"Generated {len(posts)} posts")
    return posts


def run_publishing(max_posts: int = 3):
    """Phase 3: Publish approved posts."""
    from publisher.threads_publisher import PublishWorker

    logger.info("=" * 50)
    logger.info("PHASE 3: Publishing")
    logger.info("=" * 50)

    worker = PublishWorker()
    count = worker.run_once(max_posts=max_posts)
    logger.info(f"Published {count} posts")
    return count


async def run_full_pipeline(
    top_trends: int = 5,
    platform: str = "threads",
    max_publish: int = 3,
    skip_publish: bool = False,
):
    """Run the complete pipeline end-to-end."""
    start = datetime.utcnow()
    logger.info(f"\n{'='*60}")
    logger.info(f"INVICTUS AI PIPELINE — {start.isoformat()}")
    logger.info(f"{'='*60}\n")

    # Phase 1
    trends = await run_trend_tracking()

    if not trends:
        logger.warning("No trends found. Skipping content generation.")
        return

    # Phase 2
    posts = run_content_generation(trends, top_n=top_trends, platform=platform)

    if not skip_publish:
        # Phase 3 (only publish previously approved posts — NOT just generated)
        run_publishing(max_posts=max_publish)

    elapsed = (datetime.utcnow() - start).total_seconds()
    logger.info(f"\n✅ Pipeline complete in {elapsed:.1f}s")
    logger.info(f"   Trends: {len(trends)} | New posts: {len(posts)}")


# ---------------------------------------------------------------------------
# APScheduler setup (optional — use if you want persistent scheduling)
# ---------------------------------------------------------------------------

def start_scheduled(
    trend_interval_hours: int = 4,
    publish_interval_minutes: int = 60,
):
    """Start the scheduler using APScheduler."""
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
        from apscheduler.triggers.interval import IntervalTrigger
    except ImportError:
        logger.error("APScheduler not installed. Run: pip install apscheduler")
        return

    scheduler = BlockingScheduler()

    # Trend + generation every N hours
    scheduler.add_job(
        lambda: asyncio.run(run_full_pipeline(skip_publish=True)),
        IntervalTrigger(hours=trend_interval_hours),
        id="trend_and_generate",
        name="Trend tracking + content generation",
        next_run_time=datetime.utcnow(),
    )

    # Publishing every hour
    scheduler.add_job(
        lambda: run_publishing(max_posts=3),
        IntervalTrigger(minutes=publish_interval_minutes),
        id="publish",
        name="Publish approved posts",
    )

    logger.info(f"Scheduler started:")
    logger.info(f"  Trend tracking: every {trend_interval_hours}h")
    logger.info(f"  Publishing: every {publish_interval_minutes}min")
    scheduler.start()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Invictus AI Social Media Pipeline")
    parser.add_argument("--mode", choices=["once", "schedule", "publish-only", "trends-only"],
                        default="once", help="Run mode")
    parser.add_argument("--top", type=int, default=5, help="Top N trends to process")
    parser.add_argument("--platform", default="threads", choices=["threads", "instagram", "telegram", "tiktok"])
    parser.add_argument("--max-publish", type=int, default=3)
    parser.add_argument("--trend-interval", type=int, default=4, help="Hours between trend runs (schedule mode)")
    args = parser.parse_args()

    if args.mode == "once":
        asyncio.run(run_full_pipeline(
            top_trends=args.top,
            platform=args.platform,
            max_publish=args.max_publish,
        ))
    elif args.mode == "schedule":
        start_scheduled(
            trend_interval_hours=args.trend_interval,
            publish_interval_minutes=60,
        )
    elif args.mode == "publish-only":
        run_publishing(max_posts=args.max_publish)
    elif args.mode == "trends-only":
        asyncio.run(run_trend_tracking())


if __name__ == "__main__":
    main()
