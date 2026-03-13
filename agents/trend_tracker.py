"""
Trend Tracker Agent — Invictus AI Social Media Engine
Tracks global and Kazakhstan-local trends from multiple platforms.
"""

import os
import json
import logging
import asyncio
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import Optional

import httpx
from pytrends.request import TrendReq

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


@dataclass
class Trend:
    title: str
    source: str          # google_trends | tiktok | instagram | youtube
    region: str          # KZ | GLOBAL
    score: float         # 0.0 – 1.0 relevance
    category: str        # fitness | lifestyle | nutrition | motivation | promo
    hashtags: list[str]
    url: str
    fetched_at: str


# ---------------------------------------------------------------------------
# Google Trends
# ---------------------------------------------------------------------------

class GoogleTrendsTracker:
    """Fetches trending topics from Google Trends for KZ and globally."""

    FITNESS_KEYWORDS = [
        "фитнес", "тренажерный зал", "похудение", "правильное питание",
        "gym", "fitness", "workout", "protein", "HIIT", "кардио",
        "фитнес клуб Алматы", "абонемент фитнес"
    ]

    def __init__(self):
        self.pytrends = TrendReq(hl="ru-KZ", tz=300, timeout=(10, 25))

    def fetch_trending_searches(self, region: str = "KZ") -> list[Trend]:
        """Returns today's trending searches."""
        trends: list[Trend] = []
        try:
            df = self.pytrends.trending_searches(pn="kazakhstan" if region == "KZ" else "united_states")
            for _, row in df.iterrows():
                title = str(row[0])
                trends.append(Trend(
                    title=title,
                    source="google_trends",
                    region=region,
                    score=0.7,
                    category=self._classify(title),
                    hashtags=[f"#{title.replace(' ', '')}"],
                    url=f"https://trends.google.com/trends/trendingsearches/daily?geo={region}",
                    fetched_at=datetime.utcnow().isoformat(),
                ))
        except Exception as e:
            logger.warning(f"Google Trends trending_searches failed: {e}")
        return trends

    def fetch_interest_over_time(self, keywords: Optional[list[str]] = None) -> list[Trend]:
        """Returns interest scores for fitness-related keywords."""
        keywords = keywords or self.FITNESS_KEYWORDS[:5]
        trends: list[Trend] = []
        try:
            self.pytrends.build_payload(keywords, cat=0, timeframe="now 7-d", geo="KZ")
            df = self.pytrends.interest_over_time()
            if df.empty:
                return trends
            latest = df.iloc[-1]
            for kw in keywords:
                if kw in latest and latest[kw] > 20:
                    trends.append(Trend(
                        title=kw,
                        source="google_trends",
                        region="KZ",
                        score=min(latest[kw] / 100, 1.0),
                        category=self._classify(kw),
                        hashtags=[f"#{kw.replace(' ', '')}"],
                        url="https://trends.google.com",
                        fetched_at=datetime.utcnow().isoformat(),
                    ))
        except Exception as e:
            logger.warning(f"Google Trends interest_over_time failed: {e}")
        return trends

    def fetch_related_queries(self, keyword: str = "фитнес") -> list[Trend]:
        """Related rising queries for a keyword."""
        trends: list[Trend] = []
        try:
            self.pytrends.build_payload([keyword], geo="KZ", timeframe="now 7-d")
            related = self.pytrends.related_queries()
            rising = related.get(keyword, {}).get("rising")
            if rising is not None and not rising.empty:
                for _, row in rising.head(10).iterrows():
                    query = str(row["query"])
                    trends.append(Trend(
                        title=query,
                        source="google_trends",
                        region="KZ",
                        score=min(row["value"] / 5000, 1.0),
                        category=self._classify(query),
                        hashtags=[f"#{query.replace(' ', '')}"],
                        url="https://trends.google.com",
                        fetched_at=datetime.utcnow().isoformat(),
                    ))
        except Exception as e:
            logger.warning(f"Google Trends related_queries failed: {e}")
        return trends

    def _classify(self, text: str) -> str:
        text = text.lower()
        if any(w in text for w in ["еда", "питание", "белок", "протеин", "калори", "diet", "nutrition"]):
            return "nutrition"
        if any(w in text for w in ["похуд", "вес", "жир", "сжечь", "slim", "weight"]):
            return "weightloss"
        if any(w in text for w in ["мотив", "motivat", "цель", "goal", "успех"]):
            return "motivation"
        if any(w in text for w in ["акци", "скидк", "абонемент", "promo", "sale", "offer"]):
            return "promo"
        return "fitness"


# ---------------------------------------------------------------------------
# TikTok Trends (via Apify public API)
# ---------------------------------------------------------------------------

class TikTokTrendTracker:
    """
    Fetches TikTok trends using Apify's TikTok Trends scraper.
    Falls back gracefully if API key is not set.
    """

    APIFY_ACTOR_URL = "https://api.apify.com/v2/acts/fetchly~tiktok-trends-api/run-sync-get-dataset-items"

    def __init__(self, apify_token: str = ""):
        self.token = apify_token or os.getenv("APIFY_TOKEN", "")

    async def fetch_trends(self, country_code: str = "KZ", limit: int = 20) -> list[Trend]:
        if not self.token:
            logger.warning("APIFY_TOKEN not set — skipping TikTok trend fetch")
            return []

        payload = {
            "countryCode": country_code,
            "period": "7",
            "maxItems": limit,
        }
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    self.APIFY_ACTOR_URL,
                    params={"token": self.token},
                    json=payload,
                )
                resp.raise_for_status()
                items = resp.json()
        except Exception as e:
            logger.warning(f"TikTok Apify fetch failed: {e}")
            return []

        trends: list[Trend] = []
        for item in items:
            title = item.get("title") or item.get("hashtag") or item.get("name", "")
            if not title:
                continue
            trends.append(Trend(
                title=title,
                source="tiktok",
                region=country_code,
                score=min(item.get("popularityScore", 50) / 100, 1.0),
                category=self._classify(title),
                hashtags=[f"#{h.lstrip('#')}" for h in item.get("hashtags", [title])],
                url=item.get("url", "https://www.tiktok.com/trending"),
                fetched_at=datetime.utcnow().isoformat(),
            ))
        return trends

    def _classify(self, text: str) -> str:
        text = text.lower()
        if any(w in text for w in ["food", "еда", "recipe", "рецепт"]):
            return "nutrition"
        if any(w in text for w in ["workout", "gym", "фитнес", "тренировка"]):
            return "fitness"
        if any(w in text for w in ["girl", "женщин", "девушк"]):
            return "women_fitness"
        return "lifestyle"


# ---------------------------------------------------------------------------
# YouTube Trends (via YouTube Data API v3)
# ---------------------------------------------------------------------------

class YouTubeTrendTracker:
    """Fetches trending YouTube videos in the fitness category for KZ."""

    BASE_URL = "https://www.googleapis.com/youtube/v3/videos"

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or os.getenv("YOUTUBE_API_KEY", "")

    async def fetch_trends(self, region_code: str = "KZ", max_results: int = 10) -> list[Trend]:
        if not self.api_key:
            logger.warning("YOUTUBE_API_KEY not set — skipping YouTube trend fetch")
            return []

        params = {
            "part": "snippet,statistics",
            "chart": "mostPopular",
            "regionCode": region_code,
            "videoCategoryId": "17",  # Sports
            "maxResults": max_results,
            "key": self.api_key,
        }
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(self.BASE_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:
            logger.warning(f"YouTube API fetch failed: {e}")
            return []

        trends: list[Trend] = []
        for item in data.get("items", []):
            snippet = item["snippet"]
            stats = item.get("statistics", {})
            view_count = int(stats.get("viewCount", 0))
            trends.append(Trend(
                title=snippet["title"],
                source="youtube",
                region=region_code,
                score=min(view_count / 1_000_000, 1.0),
                category="fitness",
                hashtags=[f"#{t.strip('#').replace(' ', '')}" for t in snippet.get("tags", [])[:5]],
                url=f"https://www.youtube.com/watch?v={item['id']}",
                fetched_at=datetime.utcnow().isoformat(),
            ))
        return trends


# ---------------------------------------------------------------------------
# EnsembleData — Instagram + TikTok (optional paid API)
# ---------------------------------------------------------------------------

class EnsembleDataTracker:
    """
    Uses EnsembleData API to fetch Instagram and TikTok hashtag trends.
    https://ensembledata.com
    """

    BASE_URL = "https://api.ensembledata.com/v1"

    def __init__(self, api_token: str = ""):
        self.token = api_token or os.getenv("ENSEMBLE_API_TOKEN", "")

    async def fetch_instagram_hashtags(self, hashtags: list[str]) -> list[Trend]:
        if not self.token:
            return []
        trends: list[Trend] = []
        async with httpx.AsyncClient(timeout=30) as client:
            for tag in hashtags:
                try:
                    resp = await client.get(
                        f"{self.BASE_URL}/instagram/hashtag/top-posts",
                        params={"name": tag, "token": self.token},
                    )
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    post_count = data.get("data", {}).get("edge_hashtag_to_media", {}).get("count", 0)
                    trends.append(Trend(
                        title=f"#{tag}",
                        source="instagram",
                        region="GLOBAL",
                        score=min(post_count / 10_000_000, 1.0),
                        category="fitness",
                        hashtags=[f"#{tag}"],
                        url=f"https://www.instagram.com/explore/tags/{tag}/",
                        fetched_at=datetime.utcnow().isoformat(),
                    ))
                except Exception as e:
                    logger.warning(f"EnsembleData hashtag fetch failed for #{tag}: {e}")
        return trends


# ---------------------------------------------------------------------------
# Master Trend Aggregator
# ---------------------------------------------------------------------------

class TrendAggregator:
    """
    Orchestrates all trackers and returns a merged, deduplicated,
    relevance-ranked list of trends.
    """

    FITNESS_HASHTAGS = [
        "фитнес", "fitness", "gym", "workout", "тренировка",
        "похудение", "правильноепитание", "ЗОЖ", "bodybuilding",
        "кардио", "invictus", "invictusfitness", "фитнесалматы",
    ]

    def __init__(self):
        self.google = GoogleTrendsTracker()
        self.tiktok = TikTokTrendTracker()
        self.youtube = YouTubeTrendTracker()
        self.ensemble = EnsembleDataTracker()

    async def run(self, save_to: str = "data/trends/latest.json") -> list[Trend]:
        logger.info("Starting trend aggregation...")

        # Sync calls (pytrends is not async)
        google_trending = self.google.fetch_trending_searches("KZ")
        google_interest = self.google.fetch_interest_over_time()
        google_related = self.google.fetch_related_queries("фитнес")

        # Async calls
        tiktok_kz, tiktok_global, youtube_kz, instagram = await asyncio.gather(
            self.tiktok.fetch_trends("KZ"),
            self.tiktok.fetch_trends("US"),
            self.youtube.fetch_trends("KZ"),
            self.ensemble.fetch_instagram_hashtags(self.FITNESS_HASHTAGS[:5]),
            return_exceptions=True,
        )

        all_trends: list[Trend] = []
        for group in [google_trending, google_interest, google_related,
                      tiktok_kz, tiktok_global, youtube_kz, instagram]:
            if isinstance(group, list):
                all_trends.extend(group)

        # Deduplicate by title (case-insensitive)
        seen: set[str] = set()
        unique: list[Trend] = []
        for t in all_trends:
            key = t.title.lower().strip()
            if key not in seen:
                seen.add(key)
                unique.append(t)

        # Sort by score descending
        unique.sort(key=lambda x: x.score, reverse=True)

        # Persist
        os.makedirs(os.path.dirname(save_to), exist_ok=True)
        with open(save_to, "w", encoding="utf-8") as f:
            json.dump([asdict(t) for t in unique], f, ensure_ascii=False, indent=2)

        logger.info(f"Aggregated {len(unique)} unique trends → saved to {save_to}")
        return unique


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

async def main():
    aggregator = TrendAggregator()
    trends = await aggregator.run()
    print(f"\n✅ Fetched {len(trends)} trends\n")
    for t in trends[:10]:
        print(f"  [{t.source:15s}] [{t.region}] {t.title[:60]:<60} score={t.score:.2f}  cat={t.category}")


if __name__ == "__main__":
    asyncio.run(main())
