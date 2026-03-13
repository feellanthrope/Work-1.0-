"""
Tests for ContentGenerator.
Uses mocked Claude API — does NOT make real API calls.
"""

import json
import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture
def generator():
    with patch("anthropic.Anthropic") as MockAnthropic:
        mock_client = MagicMock()
        MockAnthropic.return_value = mock_client

        # Mock Claude response
        mock_message = MagicMock()
        mock_message.content = [MagicMock(text=json.dumps({
            "text": "💪 Хочешь сжечь жир быстро? Попробуй HIIT — 20 минут и ты выжат как лимон!",
            "hashtags": ["#Invictus", "#InvictusFitness", "#HIIT", "#фитнес", "#тренировка"],
            "cta": "Запишись на первую тренировку бесплатно → invictus.kz"
        }))]
        mock_client.messages.create.return_value = mock_message

        from agents.content_generator import ContentGenerator
        gen = ContentGenerator(api_key="test-key")
        gen.client = mock_client
        return gen


def test_generate_russian_post(generator):
    post = generator.generate(
        trend_title="HIIT тренировки",
        trend_category="fitness",
        product="invictus_fitness",
        language="ru",
        platform="threads",
    )
    assert post.language == "ru"
    assert post.product == "invictus_fitness"
    assert post.platform == "threads"
    assert post.status == "pending_review"
    assert "#Invictus" in post.hashtags
    assert len(post.text) > 0


def test_generate_kazakh_post(generator):
    post = generator.generate(
        trend_title="фитнес",
        trend_category="fitness",
        product="invictus_go",
        language="kz",
        platform="threads",
    )
    assert post.language == "kz"
    assert post.product == "invictus_go"


def test_generate_batch(generator):
    trends = [
        {"title": "HIIT", "category": "fitness", "source": "google_trends"},
        {"title": "похудение", "category": "weightloss", "source": "tiktok"},
    ]
    posts = generator.generate_batch(trends, languages=["ru"], platform="threads")
    assert len(posts) == 2


def test_pick_product(generator):
    assert generator._pick_product("women_fitness") == "invictus_girls"
    assert generator._pick_product("weightloss") == "invictus_go"
    assert generator._pick_product("promo") == "invictus_fitness"
    assert generator._pick_product("unknown") == "general"


def test_post_id_format(generator):
    post = generator.generate(
        trend_title="Test trend",
        language="ru",
        platform="threads",
    )
    assert post.id.startswith("post_")
    assert "_ru" in post.id
