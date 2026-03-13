"""
Moderation Dashboard — Invictus AI Social Media Engine

FastAPI backend + Jinja2 HTML UI.
Marketers review, edit, approve or reject AI-generated posts.
Approved posts are queued for publishing.
"""

import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="Invictus SMM Dashboard", version="1.0.0")

# Paths
BASE_DIR = Path(__file__).parent.parent
POSTS_PENDING = BASE_DIR / "data" / "posts" / "pending.json"
POSTS_APPROVED = BASE_DIR / "data" / "approved" / "queue.json"

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_posts(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_posts(posts: list[dict], path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(posts, f, ensure_ascii=False, indent=2)


def get_post_by_id(post_id: str) -> tuple[Optional[dict], int]:
    posts = load_posts(POSTS_PENDING)
    for i, p in enumerate(posts):
        if p["id"] == post_id:
            return p, i
    return None, -1


def status_badge(status: str) -> str:
    colors = {
        "pending_review": "#f59e0b",
        "approved": "#10b981",
        "rejected": "#ef4444",
        "published": "#6366f1",
        "draft": "#94a3b8",
    }
    return colors.get(status, "#94a3b8")


# Register helper in Jinja2
templates.env.globals["status_badge"] = status_badge


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index(request: Request, filter_status: str = "pending_review"):
    posts = load_posts(POSTS_PENDING)
    if filter_status != "all":
        posts = [p for p in posts if p.get("status") == filter_status]
    counts = {}
    all_posts = load_posts(POSTS_PENDING)
    for p in all_posts:
        s = p.get("status", "draft")
        counts[s] = counts.get(s, 0) + 1
    return templates.TemplateResponse("index.html", {
        "request": request,
        "posts": posts,
        "filter_status": filter_status,
        "counts": counts,
    })


@app.get("/post/{post_id}", response_class=HTMLResponse)
async def view_post(request: Request, post_id: str):
    post, _ = get_post_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    return templates.TemplateResponse("post_detail.html", {
        "request": request,
        "post": post,
    })


@app.post("/post/{post_id}/approve")
async def approve_post(
    post_id: str,
    edited_text: str = Form(""),
    reviewer_note: str = Form(""),
):
    posts = load_posts(POSTS_PENDING)
    updated = False
    approved_post = None
    for p in posts:
        if p["id"] == post_id:
            if edited_text.strip():
                p["text"] = edited_text.strip()
            p["status"] = "approved"
            p["approved_at"] = datetime.utcnow().isoformat()
            p["reviewer_note"] = reviewer_note
            approved_post = p
            updated = True
            break

    if not updated:
        raise HTTPException(status_code=404, detail="Post not found")

    save_posts(posts, POSTS_PENDING)

    # Add to publish queue
    queue = load_posts(POSTS_APPROVED)
    queue.append(approved_post)
    save_posts(queue, POSTS_APPROVED)

    return RedirectResponse(url=f"/?filter_status=pending_review", status_code=303)


@app.post("/post/{post_id}/reject")
async def reject_post(
    post_id: str,
    reviewer_note: str = Form(""),
):
    posts = load_posts(POSTS_PENDING)
    updated = False
    for p in posts:
        if p["id"] == post_id:
            p["status"] = "rejected"
            p["reviewer_note"] = reviewer_note
            updated = True
            break

    if not updated:
        raise HTTPException(status_code=404, detail="Post not found")

    save_posts(posts, POSTS_PENDING)
    return RedirectResponse(url="/?filter_status=pending_review", status_code=303)


@app.post("/post/{post_id}/edit")
async def edit_post(
    post_id: str,
    text: str = Form(...),
    hashtags: str = Form(""),
):
    posts = load_posts(POSTS_PENDING)
    for p in posts:
        if p["id"] == post_id:
            p["text"] = text.strip()
            if hashtags:
                p["hashtags"] = [h.strip() for h in hashtags.split(",") if h.strip()]
            break
    save_posts(posts, POSTS_PENDING)
    return RedirectResponse(url=f"/post/{post_id}", status_code=303)


class RegenerateRequest(BaseModel):
    product: Optional[str] = None
    language: Optional[str] = None
    extra_context: Optional[str] = None


@app.post("/post/{post_id}/regenerate")
async def regenerate_post(post_id: str, req: RegenerateRequest):
    """Trigger AI re-generation for a specific post."""
    from agents.content_generator import ContentGenerator

    post, idx = get_post_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    gen = ContentGenerator()
    new_post = gen.generate(
        trend_title=post["trend_title"],
        trend_category="fitness",
        trend_source=post.get("trend_source", "manual"),
        product=req.product or post.get("product", "general"),
        language=req.language or post.get("language", "ru"),
        platform=post.get("platform", "threads"),
        extra_context=req.extra_context or "",
    )
    posts = load_posts(POSTS_PENDING)
    posts[idx]["text"] = new_post.text
    posts[idx]["hashtags"] = new_post.hashtags
    save_posts(posts, POSTS_PENDING)
    return {"status": "ok", "new_text": new_post.text}


@app.get("/api/stats")
async def get_stats():
    posts = load_posts(POSTS_PENDING)
    queue = load_posts(POSTS_APPROVED)
    counts: dict[str, int] = {}
    for p in posts:
        s = p.get("status", "draft")
        counts[s] = counts.get(s, 0) + 1
    return {
        "total_posts": len(posts),
        "pending_review": counts.get("pending_review", 0),
        "approved": counts.get("approved", 0),
        "rejected": counts.get("rejected", 0),
        "published": counts.get("published", 0),
        "publish_queue": len(queue),
    }


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("dashboard.app:app", host="0.0.0.0", port=8000, reload=True)
