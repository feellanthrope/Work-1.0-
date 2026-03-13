"""
Tests for ThreadsPublisher — always runs in dry-run mode (no real API calls).
"""

import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


@pytest.fixture
def publisher():
    from publisher.threads_publisher import ThreadsPublisher
    # No credentials → dry-run mode
    return ThreadsPublisher(user_id="", access_token="")


def test_dry_run_mode(publisher):
    assert publisher._dry_run is True


def test_publish_returns_success_in_dry_run(publisher):
    result = publisher.publish_post(
        text="Тест пост для Invictus 💪",
        hashtags=["#Invictus", "#фитнес"],
    )
    assert result["success"] is True
    assert result["dry_run"] is True
    assert result["post_id"].startswith("dry_run_post_")


def test_create_container_dry_run(publisher):
    container_id = publisher.create_text_container(
        text="Живи непобедимо!",
        hashtags=["#Invictus"],
    )
    assert container_id.startswith("dry_run_")


def test_publish_worker_empty_queue(tmp_path):
    from publisher.threads_publisher import PublishWorker, QUEUE_FILE

    with patch("publisher.threads_publisher.QUEUE_FILE", tmp_path / "queue.json"):
        worker = PublishWorker()
        count = worker.run_once(max_posts=5)
    assert count == 0
