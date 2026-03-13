"""
Threads Publisher — Invictus AI Social Media Engine

Publishes approved posts to Meta Threads via the official Threads API.
Docs: https://developers.facebook.com/docs/threads
"""

import os
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent.parent
QUEUE_FILE = BASE_DIR / "data" / "approved" / "queue.json"
PENDING_FILE = BASE_DIR / "data" / "posts" / "pending.json"


def load_json(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(data: list[dict], path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


class ThreadsPublisher:
    """
    Publishes posts to Threads using the Meta Threads Graph API.

    Setup:
    1. Create app at https://developers.facebook.com/
    2. Add Threads product to your app
    3. Generate a long-lived user access token with threads_content_publish scope
    4. Set THREADS_USER_ID and THREADS_ACCESS_TOKEN in .env
    """

    API_VERSION = "v21.0"
    BASE_URL = f"https://graph.threads.net/{API_VERSION}"

    def __init__(self, user_id: str = "", access_token: str = ""):
        self.user_id = user_id or os.getenv("THREADS_USER_ID", "")
        self.access_token = access_token or os.getenv("THREADS_ACCESS_TOKEN", "")
        if not self.user_id or not self.access_token:
            logger.warning(
                "THREADS_USER_ID or THREADS_ACCESS_TOKEN not set. "
                "Publisher will run in dry-run mode."
            )

    @property
    def _dry_run(self) -> bool:
        return not (self.user_id and self.access_token)

    def _post(self, endpoint: str, data: dict) -> dict:
        url = f"{self.BASE_URL}/{endpoint}"
        data["access_token"] = self.access_token
        with httpx.Client(timeout=30) as client:
            resp = client.post(url, data=data)
            resp.raise_for_status()
            return resp.json()

    def _get(self, endpoint: str, params: dict = {}) -> dict:
        url = f"{self.BASE_URL}/{endpoint}"
        params = {**params, "access_token": self.access_token}
        with httpx.Client(timeout=30) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()

    def create_text_container(self, text: str, hashtags: list[str]) -> str:
        """Step 1: Create a media container. Returns container_id."""
        full_text = f"{text}\n\n{' '.join(hashtags)}"
        if len(full_text) > 500:
            full_text = full_text[:497] + "..."

        if self._dry_run:
            fake_id = f"dry_run_{int(time.time())}"
            logger.info(f"[DRY RUN] Would create container for: {full_text[:80]}...")
            return fake_id

        result = self._post(f"{self.user_id}/threads", {
            "media_type": "TEXT",
            "text": full_text,
        })
        container_id = result.get("id")
        logger.info(f"Created container: {container_id}")
        return container_id

    def publish_container(self, container_id: str) -> str:
        """Step 2: Publish the container. Returns post_id."""
        if self._dry_run:
            fake_post_id = f"dry_run_post_{int(time.time())}"
            logger.info(f"[DRY RUN] Would publish container {container_id} → {fake_post_id}")
            return fake_post_id

        # Wait a moment before publishing (Meta recommends this)
        time.sleep(2)

        result = self._post(f"{self.user_id}/threads_publish", {
            "creation_id": container_id,
        })
        post_id = result.get("id")
        logger.info(f"Published post: {post_id}")
        return post_id

    def publish_post(self, text: str, hashtags: list[str]) -> dict:
        """Full publish flow: container → publish. Returns result dict."""
        try:
            container_id = self.create_text_container(text, hashtags)
            post_id = self.publish_container(container_id)
            return {
                "success": True,
                "post_id": post_id,
                "container_id": container_id,
                "url": f"https://www.threads.net/t/{post_id}" if not self._dry_run else None,
                "dry_run": self._dry_run,
            }
        except httpx.HTTPStatusError as e:
            logger.error(f"Threads API error: {e.response.status_code} — {e.response.text}")
            return {"success": False, "error": str(e)}
        except Exception as e:
            logger.error(f"Publish failed: {e}")
            return {"success": False, "error": str(e)}

    def get_user_threads(self, limit: int = 10) -> list[dict]:
        """Fetch recent posts from Threads account."""
        if self._dry_run:
            return []
        result = self._get(f"{self.user_id}/threads", {
            "fields": "id,text,timestamp,permalink",
            "limit": limit,
        })
        return result.get("data", [])

    def get_insights(self, post_id: str) -> dict:
        """Fetch engagement metrics for a published post."""
        if self._dry_run:
            return {}
        result = self._get(f"{post_id}/insights", {
            "metric": "likes,replies,reposts,quotes,views",
        })
        return result.get("data", {})


class PublishWorker:
    """
    Processes the approved posts queue and publishes them to Threads.
    Can be run on a schedule (cron / APScheduler).
    """

    def __init__(self):
        self.threads = ThreadsPublisher()

    def run_once(self, max_posts: int = 5) -> int:
        """Publish up to max_posts from the queue. Returns number published."""
        queue = load_json(QUEUE_FILE)
        if not queue:
            logger.info("Publish queue is empty")
            return 0

        to_publish = [p for p in queue if p.get("status") == "approved"][:max_posts]
        pending_posts = load_json(PENDING_FILE)
        pending_index = {p["id"]: i for i, p in enumerate(pending_posts)}

        published_count = 0
        for post in to_publish:
            logger.info(f"Publishing post {post['id']} ({post['language']}) to {post['platform']}")
            result = self.threads.publish_post(
                text=post["text"],
                hashtags=post.get("hashtags", []),
            )

            if result["success"]:
                post["status"] = "published"
                post["published_at"] = datetime.utcnow().isoformat()
                post["threads_post_id"] = result.get("post_id", "")
                post["threads_url"] = result.get("url", "")
                published_count += 1

                # Update status in pending.json too
                idx = pending_index.get(post["id"])
                if idx is not None:
                    pending_posts[idx]["status"] = "published"
                    pending_posts[idx]["published_at"] = post["published_at"]
                    pending_posts[idx]["threads_url"] = post.get("threads_url", "")
            else:
                logger.error(f"Failed to publish {post['id']}: {result.get('error')}")
                post["last_error"] = result.get("error", "")

        save_json(queue, QUEUE_FILE)
        save_json(pending_posts, PENDING_FILE)
        logger.info(f"Published {published_count} posts")
        return published_count


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Publish approved posts to Threads")
    parser.add_argument("--max", type=int, default=5, help="Max posts to publish per run")
    args = parser.parse_args()

    worker = PublishWorker()
    count = worker.run_once(max_posts=args.max)
    print(f"\n✅ Published {count} posts to Threads")


if __name__ == "__main__":
    main()
