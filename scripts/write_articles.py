"""Rewrite queued RSS items into original PickStyleGo luxury fashion magazine articles across 6 editorial desks."""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from config import ARTICLES_JSON, BRAND_NAME
from editorial_guard import audit_article
from gemini_client import GeminiClient
from media_engine import fetch_and_prepare_image, queue_pending_image_request

EDITORIAL_PERSONAS: Dict[str, Dict[str, str]] = {
    "fashion": {
        "name": "Claire Vance",
        "desk": "Fashion & Street Style Desk",
        "tone": "sharp, discerning fashion editor analyzing silhouette, tailoring, and global street style",
    },
    "beauty": {
        "name": "Nadia Kim",
        "desk": "Beauty & Skincare Editor",
        "tone": "authoritative beauty journalist blending backstage artistry with evidence-based skincare",
    },
    "runway": {
        "name": "Sophia Chen",
        "desk": "Runway & Collections Critic",
        "tone": "poised front-row critic interpreting couture craftsmanship and luxury house direction",
    },
    "culture": {
        "name": "Julian Mercer",
        "desk": "Culture & Arts Desk",
        "tone": "culturally fluent essayist connecting fashion, cinema, gallery exhibitions, and modern taste",
    },
    "shopping": {
        "name": "Ava Sterling",
        "desk": "Market & Shopping Editor",
        "tone": "selective luxury market editor curating timeless investment pieces and tailoring staples",
    },
    "style": {
        "name": "Camille Diorio",
        "desk": "Style & Wardrobe Architect",
        "tone": "chic wardrobe minimalist teaching effortless tonal dressing and high-low pairings",
    },
}

FASHION_CATEGORIES = ("fashion", "beauty", "runway", "culture", "shopping", "style")


def _plain_text(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", "", html.unescape(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip()


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:72].strip("-") or "pickstylego-editorial"


def _parse_iso(ts: str) -> datetime:
    try:
        dt = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.fromtimestamp(0, tz=timezone.utc)


def _pick_persona(category: str, sub_category: str) -> Dict[str, str]:
    key = (sub_category or category or "fashion").strip().lower()
    return EDITORIAL_PERSONAS.get(key, EDITORIAL_PERSONAS["fashion"])


def _select_next_queued_item(
    articles: List[Dict[str, Any]],
    tried_ids: Set[str],
) -> Optional[Tuple[int, Dict[str, Any]]]:
    """Select next queued item favoring under-represented fashion sections and recent news."""
    candidates: List[Tuple[int, Dict[str, Any]]] = [
        (i, a)
        for i, a in enumerate(articles)
        if a.get("status") == "queued" and a.get("id") not in tried_ids
    ]
    if not candidates:
        return None

    published = [a for a in articles if a.get("status") == "published"]
    cat_counts: Dict[str, int] = {c: 0 for c in FASHION_CATEGORIES}
    for art in published:
        c = str(art.get("sub_category") or art.get("category") or "fashion").lower()
        if c in cat_counts:
            cat_counts[c] += 1

    last_cat = ""
    if published:
        latest = max(published, key=lambda x: _parse_iso(x.get("published_at", "")))
        last_cat = str(latest.get("sub_category") or latest.get("category") or "").lower()

    def _score(pair: Tuple[int, Dict[str, Any]]) -> Tuple[int, int, int, datetime]:
        _, item = pair
        cat = str(item.get("sub_category") or item.get("category") or "fashion").lower()
        cnt = cat_counts.get(cat, 0)
        not_repeat = 1 if cat != last_cat else 0
        tier_pref = 1 if (item.get("tier") or "core") == "core" else 0
        pub_dt = _parse_iso(item.get("published_at", ""))
        return (not_repeat, -cnt, tier_pref, pub_dt)

    return max(candidates, key=_score)


def rewrite_queued_articles(max_per_run: int = 3) -> int:
    if not ARTICLES_JSON.exists():
        print("[write_articles] data/articles.json missing.")
        return 0

    articles: List[Dict[str, Any]] = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))
    gemini = GeminiClient()
    if not gemini.has_keys():
        print("[write_articles] No Gemini API keys configured; skipping rewrite.")
        return 0

    published_count = 0
    tried_ids: Set[str] = set()
    max_attempts = max_per_run + 4
    brand_display = (BRAND_NAME or "PickStyleGo").strip().upper()

    for _ in range(max_attempts):
        if published_count >= max_per_run:
            break

        picked = _select_next_queued_item(articles, tried_ids)
        if not picked:
            break

        idx, item = picked
        tried_ids.add(item.get("id", f"idx-{idx}"))

        category = str(item.get("category") or "fashion").lower()
        if category not in FASHION_CATEGORIES:
            category = "fashion"
        sub_category = str(item.get("sub_category") or category).lower()
        if sub_category not in FASHION_CATEGORIES:
            sub_category = category

        persona = _pick_persona(category, sub_category)
        raw_title = item.get("raw_title") or item.get("title", "")
        raw_summary = item.get("raw_summary") or item.get("excerpt", "")
        source_name = item.get("source_name", "Fashion Wire")

        prompt = f"""You are writing an editorial feature for "{brand_display}", a luxury fashion, beauty, runway & culture magazine (similar in sophistication to ELLE and Harper's Bazaar).
Assigned Desk: {persona['desk']} — Author: {persona['name']} ({persona['tone']}).
Section: {sub_category}
Source Headline: {raw_title}
Source Notes: {raw_summary}
Source Desk: {source_name}

Write a 100% original U.S. English magazine feature strictly between 500 and 780 words.
Rules:
- Use clean semantic HTML in body_html (<p>, <h2>, <blockquote>, <ul>, <li>, <strong>).
- Include at least two crisp <h2> editorial subheadings and exactly ONE memorable <blockquote> pull-quote capturing the thesis.
- Write in poised, authoritative fashion journalism voice—never robotic filler or generic blog clichés ("in today's fast-paced world", "delve into", "game-changer", "in conclusion", "look no further", "elevate your").
- Stick strictly to facts implied by the source notes; never invent direct quotes or statistics.
- Suggest a clean 3-5 word editorial fashion photography search query in image_query (no brand logos or watermarks).

Return strictly JSON:
{{
  "title": "Chic editorial magazine headline (45-78 chars, plain text, no HTML tags)",
  "excerpt": "1-2 sentence plain-text editorial deck without HTML tags (110-175 chars)",
  "body_html": "<p>...</p><h2>...</h2><p>...</p><blockquote>...</blockquote>...",
  "image_query": "short fashion editorial photo query",
  "image_alt": "descriptive editorial alt text"
}}"""

        try:
            draft = gemini.generate_json(prompt, max_output_tokens=2600, temperature=0.45)
            new_title = _plain_text(draft["title"])
            body_html = draft["body_html"].strip()
            passed, issues, metrics = audit_article(
                new_title, body_html, sub_category, min_words=350, max_words=1000
            )
            if not passed:
                print(f"[write_articles] Editorial guard flagged {item['id']}: {issues}")
                continue

            slug = _slugify(new_title)
            short_hash = hashlib.sha256(f"{item['id']}|{slug}".encode("utf-8")).hexdigest()[:6]
            img_query = (draft.get("image_query") or new_title).strip()
            img_local, credit_html = fetch_and_prepare_image(
                img_query,
                new_title,
                sub_category,
                short_hash,
                gemini=gemini,
            )

            item["title"] = new_title
            item["slug"] = slug
            item["hash6"] = short_hash
            item["category"] = sub_category
            item["sub_category"] = sub_category
            item["author"] = persona["name"]
            item["persona"] = persona["desk"]
            item["excerpt"] = _plain_text(draft.get("excerpt", ""))[:220]
            item["body_html"] = body_html
            item["image_alt"] = _plain_text(draft.get("image_alt", new_title)) or new_title
            item["image_query"] = img_query
            item["word_count"] = metrics["word_count"]

            if not img_local or not credit_html:
                item["status"] = "pending_image"
                queue_pending_image_request(
                    dict(item),
                    [img_query, new_title],
                    reason="no_clean_stock_passed_vision_qc",
                )
                print(f"[write_articles] Queued {item['id']} into image_requests.json (pending photo QC).")
                continue

            item["image_local"] = img_local
            item["media_credit_html"] = credit_html
            item["status"] = "published"
            item["published_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            published_count += 1
        except Exception as exc:
            print(f"[write_articles] Failed item {item.get('id')}: {exc}")

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[write_articles] Published {published_count} rewritten fashion articles.")
    return published_count


if __name__ == "__main__":
    rewrite_queued_articles()
