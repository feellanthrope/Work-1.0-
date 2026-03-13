"""
AI Content Generator — Invictus AI Social Media Engine

Uses Claude API to generate brand-aligned social media posts
in Russian and Kazakh based on trending topics.
"""

import os
import json
import logging
import asyncio
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import Literal

import anthropic

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Brand voice & knowledge base
# ---------------------------------------------------------------------------

INVICTUS_BRAND_GUIDE = """
БРЕНД: Invictus — сеть фитнес-клубов №1 в Казахстане
СЛОГАН: "Будь непобедимым"

ПРОДУКТЫ:
1. Invictus Fitness — основные фитнес-клубы (55+ клубов по всему Казахстану)
2. Invictus GO — доступный формат с премиальным оборудованием, франшиза
3. Invictus Girls — эксклюзивные женские залы, уютная атмосфера, женские программы

ЦЕЛЕВАЯ АУДИТОРИЯ:
- Возраст: 18–45 лет
- Казахстан: Алматы, Астана, Шымкент и другие города
- Активные клиенты: 85 000+
- Мужчины и женщины, разный уровень подготовки

ТОНАЛЬНОСТЬ:
- Энергичный, мотивирующий, честный
- Не слишком формальный, живой язык
- Поддерживающий, инклюзивный
- Никаких пустых обещаний ("похудей за 7 дней") — только честные результаты

ЗАПРЕЩЕНО:
- Медицинские обещания
- Унижение тела или внешности
- Агрессивный продающий тон
- Копирование постов конкурентов

ЭМОДЖИ: Использовать умеренно. Всегда включать 1-2 релевантных.
ХЭШТЕГИ: Всегда добавлять 5-8 хэштегов. Обязательно #Invictus или #InvictusFitness.
CTA (призыв к действию): Каждый пост должен содержать мягкий CTA.
"""

PRODUCT_CONTEXT = {
    "invictus_fitness": """
Invictus Fitness — флагманский продукт. Просторные залы, профессиональное оборудование,
бассейны, групповые тренировки, персональные тренеры. Для тех, кто хочет полный фитнес-опыт.
Годовой абонемент в 35 клубов — от 18 250 ₸/мес.
""",
    "invictus_go": """
Invictus GO — доступный формат с премиальным оборудованием. Франшиза по всему Казахстану.
Для занятых людей, кто хочет эффективно тренироваться без лишнего. Быстро, удобно, по-умному.
""",
    "invictus_girls": """
Invictus Girls — только для женщин. Уютная атмосфера, женские групповые программы,
внимательные тренеры. Безопасное пространство для любого уровня подготовки.
""",
    "general": "Общий пост для всей сети Invictus.",
}

# ---------------------------------------------------------------------------
# Post data model
# ---------------------------------------------------------------------------

ProductType = Literal["invictus_fitness", "invictus_go", "invictus_girls", "general"]
Language = Literal["ru", "kz"]
Platform = Literal["threads", "instagram", "telegram", "tiktok"]


@dataclass
class GeneratedPost:
    id: str
    trend_title: str
    trend_source: str
    product: ProductType
    language: Language
    platform: Platform
    text: str
    hashtags: list[str]
    status: str              # draft | pending_review | approved | rejected | published
    created_at: str
    approved_at: str = ""
    published_at: str = ""
    reviewer_note: str = ""


# ---------------------------------------------------------------------------
# Content Generator
# ---------------------------------------------------------------------------

class ContentGenerator:
    """
    Generates posts using Claude API based on trend data.
    Supports Russian and Kazakh, multiple products and platforms.
    """

    MAX_TOKENS = {
        "threads": 500,
        "instagram": 800,
        "telegram": 1000,
        "tiktok": 300,
    }

    def __init__(self, api_key: str = ""):
        api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self.client = anthropic.Anthropic(api_key=api_key)

    def _build_prompt(
        self,
        trend_title: str,
        trend_category: str,
        product: ProductType,
        language: Language,
        platform: Platform,
        extra_context: str = "",
    ) -> str:
        lang_name = "казахском" if language == "kz" else "русском"
        product_info = PRODUCT_CONTEXT.get(product, PRODUCT_CONTEXT["general"])

        platform_tips = {
            "threads": "Короткий, цепляющий. Хорошо работают вопросы и провокационные утверждения. До 500 символов.",
            "instagram": "Можно длиннее. Начни с крючка в первой строке. Эмоджи каждые 2-3 предложения. До 800 символов.",
            "telegram": "Информативно и дружелюбно. Можно добавить факт или совет. До 1000 символов.",
            "tiktok": "Максимально коротко и цепляюще. Это описание к видео. До 150 символов.",
        }

        return f"""
Ты — контент-менеджер фитнес-бренда Invictus (Казахстан).
Напиши пост для платформы {platform.upper()} на {lang_name} языке.

ТРЕНД/ТЕМА: "{trend_title}" (категория: {trend_category})

ПРОДУКТ: {product.replace('_', ' ').title()}
{product_info}

РУКОВОДСТВО ПО БРЕНДУ:
{INVICTUS_BRAND_GUIDE}

ТРЕБОВАНИЯ К ПЛАТФОРМЕ:
{platform_tips.get(platform, "")}

{f"ДОПОЛНИТЕЛЬНЫЙ КОНТЕКСТ: {extra_context}" if extra_context else ""}

ЗАДАЧА:
1. Напиши основной текст поста
2. Добавь 5-8 релевантных хэштегов (обязательно #Invictus)
3. Текст должен быть живым, нерекламным
4. Обязательно включи мягкий призыв к действию (CTA)

Верни ответ строго в JSON формате:
{{
  "text": "основной текст поста без хэштегов",
  "hashtags": ["#тег1", "#тег2", ...],
  "cta": "призыв к действию"
}}
"""

    def generate(
        self,
        trend_title: str,
        trend_category: str = "fitness",
        trend_source: str = "google_trends",
        product: ProductType = "general",
        language: Language = "ru",
        platform: Platform = "threads",
        extra_context: str = "",
    ) -> GeneratedPost:
        prompt = self._build_prompt(
            trend_title, trend_category, product, language, platform, extra_context
        )

        try:
            message = self.client.messages.create(
                model="claude-opus-4-6",
                max_tokens=self.MAX_TOKENS.get(platform, 500),
                messages=[{"role": "user", "content": prompt}],
            )
            raw = message.content[0].text.strip()

            # Strip markdown code fences if present
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]

            data = json.loads(raw)
            text = data.get("text", "")
            hashtags = data.get("hashtags", [])
            cta = data.get("cta", "")

            # Append CTA to text if not already included
            if cta and cta not in text:
                text = f"{text}\n\n{cta}"

        except json.JSONDecodeError as e:
            logger.warning(f"JSON parse failed: {e}. Using raw text.")
            text = raw
            hashtags = ["#Invictus", "#InvictusFitness", "#фитнес"]
        except Exception as e:
            logger.error(f"Claude API error: {e}")
            raise

        post_id = f"post_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{product}_{language}"

        return GeneratedPost(
            id=post_id,
            trend_title=trend_title,
            trend_source=trend_source,
            product=product,
            language=language,
            platform=platform,
            text=text,
            hashtags=hashtags,
            status="pending_review",
            created_at=datetime.utcnow().isoformat(),
        )

    def generate_batch(
        self,
        trends: list[dict],
        products: list[ProductType] | None = None,
        languages: list[Language] | None = None,
        platform: Platform = "threads",
    ) -> list[GeneratedPost]:
        """
        Generate posts for top N trends across specified products and languages.
        """
        products = products or ["invictus_fitness", "invictus_go", "invictus_girls"]
        languages = languages or ["ru", "kz"]
        posts: list[GeneratedPost] = []

        for trend in trends:
            product = self._pick_product(trend.get("category", "fitness"))
            for lang in languages:
                try:
                    post = self.generate(
                        trend_title=trend["title"],
                        trend_category=trend.get("category", "fitness"),
                        trend_source=trend.get("source", "unknown"),
                        product=product,
                        language=lang,
                        platform=platform,
                    )
                    posts.append(post)
                    logger.info(f"Generated post: {post.id}")
                except Exception as e:
                    logger.error(f"Failed to generate post for trend '{trend['title']}': {e}")

        return posts

    def _pick_product(self, category: str) -> ProductType:
        """Auto-pick most relevant product based on trend category."""
        mapping = {
            "women_fitness": "invictus_girls",
            "weightloss": "invictus_go",
            "promo": "invictus_fitness",
            "nutrition": "invictus_fitness",
        }
        return mapping.get(category, "general")

    def save_posts(self, posts: list[GeneratedPost], path: str = "data/posts/pending.json"):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Load existing
        existing: list[dict] = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                existing = json.load(f)
        # Merge (avoid duplicates by id)
        existing_ids = {p["id"] for p in existing}
        for post in posts:
            if post.id not in existing_ids:
                existing.append(asdict(post))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)
        logger.info(f"Saved {len(posts)} posts to {path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(description="Generate Invictus social posts from trends")
    parser.add_argument("--trends-file", default="data/trends/latest.json")
    parser.add_argument("--platform", default="threads", choices=["threads", "instagram", "telegram", "tiktok"])
    parser.add_argument("--top", type=int, default=5, help="Use top N trends")
    parser.add_argument("--languages", nargs="+", default=["ru", "kz"])
    args = parser.parse_args()

    with open(args.trends_file, encoding="utf-8") as f:
        trends = json.load(f)[:args.top]

    generator = ContentGenerator()
    posts = generator.generate_batch(
        trends=trends,
        languages=args.languages,
        platform=args.platform,
    )
    generator.save_posts(posts)
    print(f"\n✅ Generated {len(posts)} posts → data/posts/pending.json")
    for p in posts:
        print(f"  [{p.language}] [{p.product}] {p.text[:80]}...")


if __name__ == "__main__":
    main()
