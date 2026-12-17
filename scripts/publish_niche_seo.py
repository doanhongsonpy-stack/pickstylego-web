"""Publish 1 daily Evergreen SEO pillar guide (800-1,050 words) for PickStyleGo fashion, beauty, and style readers."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List

from config import ARTICLES_JSON, BRAND_NAME, SEO_BACKLOG_JSON, SITE_URL
from editorial_guard import audit_article
from gemini_client import GeminiClient
from media_engine import fetch_and_prepare_image, queue_pending_image_request

def _current_us_season(dt: datetime | None = None) -> str:
    month = (dt or datetime.now(timezone.utc)).month
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    return "fall"


EVERGREEN_TOPICS: List[Dict[str, str]] = [
    {
        "category": "fashion",
        "sub_category": "fashion",
        "season": "spring",
        "topic": "Spring Tailoring & Trench Coat Capsule Guide: Proportion, Fabric Weight, and Styling",
        "query": "woman wearing beige trench coat paris street style",
    },
    {
        "category": "fashion",
        "sub_category": "fashion",
        "season": "winter",
        "topic": "Winter Wool Coat & Cashmere Layering Guide: How to Dress Warmly Without Bulk",
        "query": "minimalist winter wool coat street style fashion",
    },
    {
        "category": "fashion",
        "sub_category": "fashion",
        "season": "summer",
        "topic": "Summer Linen & Breathable Silk Guide: Crisp Tailoring for High-Heat City Days",
        "query": "white linen suit editorial summer fashion",
    },
    {
        "category": "fashion",
        "sub_category": "fashion",
        "season": "fall",
        "topic": "Autumn Monochrome Dressing Guide: Sculptural Blazers, Boots, and Tonal Neutrals",
        "query": "autumn blazer leather boots street style editorial",
    },
    {
        "category": "beauty",
        "sub_category": "beauty",
        "season": "all",
        "topic": "Minimalist Skincare Barrier & Glass-Skin Prep Routine Before Runway-Style Makeup",
        "query": "minimalist skincare serum beauty portrait studio",
    },
    {
        "category": "runway",
        "sub_category": "runway",
        "season": "all",
        "topic": "How to Read a Runway Collection: Silhouette, Fabrication, and Atelier Details",
        "query": "fashion runway model haute couture dress",
    },
    {
        "category": "shopping",
        "sub_category": "shopping",
        "season": "all",
        "topic": "The Investment Leather Handbag Guide: Calfskin Finishes, Stitching, and Hardware",
        "query": "luxury black leather handbag minimalist editorial",
    },
    {
        "category": "style",
        "sub_category": "style",
        "season": "all",
        "topic": "The 10-Piece Parisian Capsule Wardrobe: Building an Effortless Daily Uniform",
        "query": "minimalist fashion wardrobe rack tailored blazer",
    },
    {
        "category": "culture",
        "sub_category": "culture",
        "season": "all",
        "topic": "Essential Fashion Museums, Archival Retrospectives, and Design Exhibitions",
        "query": "modern art gallery fashion exhibition architecture",
    },
    {
        "category": "beauty",
        "sub_category": "beauty",
        "season": "all",
        "topic": "Modern Fragrance Wardrobe Guide: Woody, Floral, and Skin-Musk Layering Notes",
        "query": "minimalist glass perfume bottle editorial lighting",
    },
]


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:72].strip("-") or "pickstylego-evergreen-guide"


def publish_daily_evergreen() -> bool:
    articles: List[Dict[str, Any]] = []
    if ARTICLES_JSON.exists():
        articles = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    already_today = any(
        a.get("is_evergreen") and str(a.get("published_at", "")).startswith(today_str)
        for a in articles
    )
    if already_today:
        print(f"[publish_niche_seo] Evergreen guide already published for {today_str}.")
        return False

    gemini = GeminiClient()
    if not gemini.has_keys():
        print("[publish_niche_seo] No Gemini API keys configured; skipping evergreen generation.")
        return False

    current_season = _current_us_season()
    published_sub_counts: Dict[str, int] = {}
    for art in articles:
        if art.get("status") == "published":
            sc = str(art.get("sub_category", "")).strip().lower()
            if sc:
                published_sub_counts[sc] = published_sub_counts.get(sc, 0) + 1

    backlog: List[Dict[str, Any]] = []
    selected_backlog_idx: int | None = None
    if SEO_BACKLOG_JSON.exists():
        try:
            loaded_backlog = json.loads(SEO_BACKLOG_JSON.read_text(encoding="utf-8"))
            if isinstance(loaded_backlog, list):
                backlog = loaded_backlog
                best_score = -1.0
                for idx, entry in enumerate(backlog):
                    if isinstance(entry, dict) and entry.get("status", "pending") == "pending":
                        score = float(entry.get("priority_score", 0.0))
                        entry_season = str(entry.get("season", "all")).lower()
                        if entry_season == current_season:
                            score += 5.0
                        elif entry_season == "all":
                            score += 1.5
                        entry_sub = str(entry.get("sub_category", "")).strip().lower()
                        if entry_sub:
                            sub_cnt = published_sub_counts.get(entry_sub, 0)
                            if sub_cnt < 4:
                                score += 4.0
                            elif sub_cnt < 6:
                                score += 2.0
                        if selected_backlog_idx is None or score > best_score:
                            best_score = score
                            selected_backlog_idx = idx
        except Exception:
            backlog = []

    if selected_backlog_idx is not None:
        topic_meta = backlog[selected_backlog_idx]
    else:
        seasonal_pool = [t for t in EVERGREEN_TOPICS if t.get("season") == current_season] or EVERGREEN_TOPICS
        day_idx = datetime.now(timezone.utc).timetuple().tm_yday
        topic_meta = seasonal_pool[day_idx % len(seasonal_pool)]

    category = topic_meta["category"]
    sub_category = topic_meta.get("sub_category", "")
    target_keyword = topic_meta.get("target_keyword", "")
    secondary_kws = topic_meta.get("gsc_secondary_keywords") or []
    secondary_guidance = (
        f"\nSecondary GSC keywords to weave in naturally: {', '.join(secondary_kws[:5])}"
        if secondary_kws
        else ""
    )
    seed_faqs = topic_meta.get("faqs") if isinstance(topic_meta.get("faqs"), list) else []
    faq_guidance = (
        f"Seed FAQ questions to answer concisely: {json.dumps([f.get('question') for f in seed_faqs], ensure_ascii=False)}"
        if seed_faqs
        else "Include 3-4 practical U.S. reader FAQ question-and-answer pairs."
    )

    prompt = f"""You are Senior Style & Editorial Director at "{BRAND_NAME}" ({SITE_URL}), a luxury fashion, beauty, runway & culture magazine.
Topic: {topic_meta['topic']}
Section: {category}
Target Long-Tail Keyword: {target_keyword or topic_meta['topic']}{secondary_guidance}

Write an authoritative, timeless evergreen editorial guide strictly between 800 and 1,050 words.
Requirements:
- Poised U.S. fashion journalism voice (similar to ELLE or Harper's Bazaar)—precise fabric, tailoring, and styling guidance with zero fluff.
- NEVER use AI clichés ("in today's fast-paced world", "delve into", "tapestry", "game-changer", "unlock the secrets", "in conclusion", "look no further", "elevate your").
- Structure body_html with 4-5 clear <h2> headings, bulleted styling/care edits (<ul><li><strong>...</strong> ...</li></ul>), and ONE memorable <blockquote> pull-quote.
- {faq_guidance}

Return strictly JSON:
{{
  "title": "Chic SEO-friendly magazine headline (52-80 chars)",
  "excerpt": "Compelling 1-2 sentence editorial deck (125-165 chars)",
  "takeaways": ["Concise takeaway 1", "Concise takeaway 2", "Concise takeaway 3"],
  "body_html": "<p>...</p><h2>...</h2><blockquote>...</blockquote>...",
  "faqs": [
    {{"question": "Specific fashion or beauty reader question?", "answer": "Direct 1-3 sentence authoritative answer."}}
  ],
  "image_alt": "Descriptive editorial alt text for cover photo"
}}"""

    draft = gemini.generate_json(prompt, max_output_tokens=3072, temperature=0.4)
    title = draft["title"].strip()
    body_html = draft["body_html"].strip()

    passed, issues, metrics = audit_article(
        title, body_html, category, min_words=750, max_words=1150
    )
    if not passed:
        print(f"[publish_niche_seo] Evergreen draft failed editorial_guard: {issues}")
        return False

    slug = _slugify(title)
    item_id = f"evergreen-{today_str}-{topic_meta.get('id', category)}"
    short_hash = hashlib.sha256(f"{item_id}|{slug}".encode("utf-8")).hexdigest()[:6]
    img_local, credit_html = fetch_and_prepare_image(
        topic_meta["query"], title, category, short_hash, gemini=gemini
    )

    draft_faqs = [
        {"question": str(f.get("question", "")).strip(), "answer": str(f.get("answer", "")).strip()}
        for f in (draft.get("faqs") or [])
        if isinstance(f, dict) and str(f.get("question", "")).strip() and str(f.get("answer", "")).strip()
    ][:4]
    final_faqs = draft_faqs or seed_faqs[:4]

    published_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    article_record: Dict[str, Any] = {
        "id": item_id,
        "title": title,
        "slug": slug,
        "hash6": short_hash,
        "category": category,
        "persona": f"{BRAND_NAME} Evergreen Desk",
        "status": "published",
        "is_evergreen": True,
        "is_pillar": bool(topic_meta.get("is_pillar", True)),
        "season": str(topic_meta.get("season") or current_season),
        "excerpt": draft.get("excerpt", "").strip()[:220],
        "body_html": body_html,
        "source_name": f"{BRAND_NAME} Editorial Standards",
        "source_url": f"{SITE_URL}/editorial-policy.html",
        "published_at": published_at,
        "image_local": img_local or "",
        "image_alt": draft.get("image_alt", title).strip(),
        "image_query": topic_meta["query"],
        "media_credit_html": credit_html or "",
        "word_count": metrics["word_count"],
    }
    if sub_category:
        article_record["sub_category"] = sub_category
    if target_keyword:
        article_record["target_keyword"] = target_keyword
    if isinstance(draft.get("takeaways"), list) and draft["takeaways"]:
        article_record["takeaways"] = [str(x).strip() for x in draft["takeaways"][:4] if str(x).strip()]
    if final_faqs:
        article_record["faqs"] = final_faqs

    if not img_local or not credit_html:
        queue_pending_image_request(
            article_record,
            [topic_meta["query"], title],
            reason="no_clean_stock_passed_vision_qc",
        )
        print(f"[publish_niche_seo] Queued evergreen draft {item_id} into Pending Queue (no clean stock photo).")
        return False

    articles.insert(0, article_record)

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if selected_backlog_idx is not None:
        backlog[selected_backlog_idx]["status"] = "published"
        backlog[selected_backlog_idx]["published_at"] = published_at
        SEO_BACKLOG_JSON.write_text(
            json.dumps(backlog, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    print(f"[publish_niche_seo] Published evergreen guide ({metrics['word_count']} words): {title}")
    return True


if __name__ == "__main__":
    publish_daily_evergreen()
