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


EVERGREEN_TOPICS: List[Dict[str, Any]] = [
    {
        "id": "quiet-luxury-work-tote",
        "category": "shopping",
        "sub_category": "shopping",
        "cluster": "bags-accessories",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best quiet luxury leather work tote bags",
        "topic": "Best Quiet Luxury Leather Work Totes: Structure, Capacity, and Hardware Guide",
        "query": "woman holding minimalist structured leather tote bag city",
    },
    {
        "id": "pre-owned-lady-dior-guide",
        "category": "shopping",
        "sub_category": "shopping",
        "cluster": "bags-accessories",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "pre owned designer handbag buying guide",
        "topic": "Pre-Owned Designer Bag Buying Guide: Authentication, Quilting, and Resale Value",
        "query": "luxury quilted leather handbag editorial close up",
    },
    {
        "id": "slouchy-shoulder-vs-structured-tote",
        "category": "fashion",
        "sub_category": "fashion",
        "cluster": "bags-accessories",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "slouchy shoulder bag vs structured tote",
        "topic": "Slouchy Shoulder Bags vs. Structured Totes: Choosing Your Daily Carryall",
        "query": "street style leather shoulder bag neutral coat",
    },
    {
        "id": "compact-leather-crossbody-bags",
        "category": "shopping",
        "sub_category": "shopping",
        "cluster": "bags-accessories",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best compact textured leather crossbody bag",
        "topic": "Best Compact Textured Leather Crossbody Bags for Everyday City Errands",
        "query": "minimalist small leather crossbody bag fashion editorial",
    },
    {
        "id": "sculpted-metal-leather-belt-guide",
        "category": "style",
        "sub_category": "style",
        "cluster": "bags-accessories",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best designer style leather belt for blazers",
        "topic": "How to Choose a Sculpted Leather Belt for Blazers, Wool Coats, and Denim",
        "query": "woman wearing black leather belt over blazer editorial",
    },
    {
        "id": "low-profile-retro-sneakers-guide",
        "category": "style",
        "sub_category": "style",
        "cluster": "bags-accessories",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "how to style retro gum sole sneakers with trousers",
        "topic": "Low-Profile Retro Sneaker Buying & Styling Guide: Pairing Trainers With Tailoring",
        "query": "minimalist white retro sneakers tailored trousers street style",
    },
    {
        "id": "led-red-light-therapy-mask-guide",
        "category": "beauty",
        "sub_category": "beauty",
        "cluster": "skincare-led-beauty",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best led red light therapy face mask at home",
        "topic": "LED Red Light Therapy Face Masks Worth Buying: Wavelengths, Fit, and Routine",
        "query": "glowing skin minimalist luxury beauty skincare portrait",
    },
    {
        "id": "copper-peptide-serum-winter-barrier",
        "category": "beauty",
        "sub_category": "beauty",
        "cluster": "skincare-led-beauty",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best copper peptide serum for skin barrier",
        "topic": "Best Clinical Peptide & Copper Serums for Winter Skin Barrier Repair",
        "query": "luxury dropper skincare serum bottle minimalist studio",
    },
    {
        "id": "overnight-hydrating-lip-masks-guide",
        "category": "beauty",
        "sub_category": "beauty",
        "cluster": "skincare-led-beauty",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best hydrating overnight lip sleeping mask",
        "topic": "Best Overnight Hydrating Lip Masks Ranked: Texture, Gloss, and Barrier Care",
        "query": "glossy hydrated lips minimalist beauty editorial close up",
    },
    {
        "id": "luxury-winter-body-care-mist-layering",
        "category": "beauty",
        "sub_category": "beauty",
        "cluster": "skincare-led-beauty",
        "season": "winter",
        "buying_intent": True,
        "target_keyword": "best luxury winter body cream and mist set",
        "topic": "Winter Body Care & Scent Layering Guide: Rich Creams and Warm Mists That Last",
        "query": "luxury body cream jar aesthetic marble bathroom",
    },
    {
        "id": "cream-pocket-blush-guide",
        "category": "beauty",
        "sub_category": "beauty",
        "cluster": "makeup-fragrance",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best cream pocket blush for natural glow",
        "topic": "Best Cream Pocket Blushes for a Natural Flush: Undertones, Finish, and Longevity",
        "query": "minimalist cream blush editorial makeup portrait",
    },
    {
        "id": "quiet-luxury-signature-perfumes",
        "category": "beauty",
        "sub_category": "beauty",
        "cluster": "makeup-fragrance",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best quiet luxury floral woody perfumes",
        "topic": "Quiet Luxury Signature Perfumes: Woody, Floral, and Skin-Musk Buying Guide",
        "query": "minimalist glass perfume bottle warm sunlight editorial",
    },
    {
        "id": "five-minute-backstage-makeup-trio",
        "category": "runway",
        "sub_category": "runway",
        "cluster": "makeup-fragrance",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best minimalist makeup starter kit set",
        "topic": "The 5-Minute Backstage Makeup Edit: Building a Luminous Three-Piece Kit",
        "query": "fashion model luminous natural makeup backstage editorial",
    },
    {
        "id": "luxury-beauty-gift-sets-under-100",
        "category": "shopping",
        "sub_category": "shopping",
        "cluster": "makeup-fragrance",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best luxury beauty gift sets under 100",
        "topic": "Best Luxury Beauty Gift Sets Under $100: Travel Minis and Cult Favorites",
        "query": "aesthetic luxury beauty gift box neutral ribbon",
    },
    {
        "id": "vuori-vs-lululemon-athleisure-guide",
        "category": "style",
        "sub_category": "style",
        "cluster": "athleisure-loungewear",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "vuori vs lululemon best luxury athleisure",
        "topic": "Luxury Athleisure Buying Guide: Performance Joggers vs. High-Rise Leggings",
        "query": "chic neutral athleisure street style trench coat",
    },
    {
        "id": "brushed-flannel-luxury-loungewear-guide",
        "category": "shopping",
        "sub_category": "shopping",
        "cluster": "athleisure-loungewear",
        "season": "winter",
        "buying_intent": True,
        "target_keyword": "best brushed flannel pajama set winter loungewear",
        "topic": "Best Luxury Winter Loungewear & Flannel Pajama Sets: Fabric Weight and Fit",
        "query": "cozy minimalist white cotton pajamas morning light",
    },
    {
        "id": "winter-wool-coat-cashmere-layering",
        "category": "fashion",
        "sub_category": "fashion",
        "cluster": "quiet-luxury-wardrobe",
        "season": "winter",
        "buying_intent": True,
        "target_keyword": "best winter wool coat and cashmere layering guide",
        "topic": "Winter Wool Coat & Cashmere Layering Guide: Dress Warmly Without Bulk",
        "query": "minimalist winter wool coat street style fashion",
    },
    {
        "id": "spring-trench-coat-capsule-guide",
        "category": "fashion",
        "sub_category": "fashion",
        "cluster": "quiet-luxury-wardrobe",
        "season": "spring",
        "buying_intent": True,
        "target_keyword": "best classic beige trench coat capsule guide",
        "topic": "Spring Tailoring & Trench Coat Buying Guide: Proportion, Weight, and Styling",
        "query": "woman wearing beige trench coat paris street style",
    },
    {
        "id": "summer-linen-breathable-silk-guide",
        "category": "fashion",
        "sub_category": "fashion",
        "cluster": "quiet-luxury-wardrobe",
        "season": "summer",
        "buying_intent": True,
        "target_keyword": "best summer linen tailoring and silk staples",
        "topic": "Summer Linen & Breathable Silk Buying Guide: Crisp Tailoring for Warm Days",
        "query": "white linen suit editorial summer fashion",
    },
    {
        "id": "autumn-monochrome-blazer-boots-guide",
        "category": "fashion",
        "sub_category": "fashion",
        "cluster": "quiet-luxury-wardrobe",
        "season": "fall",
        "buying_intent": True,
        "target_keyword": "autumn monochrome blazer leather boots guide",
        "topic": "Autumn Monochrome Dressing Guide: Sculptural Blazers, Boots, and Neutrals",
        "query": "autumn blazer leather boots street style editorial",
    },
    {
        "id": "clean-botanical-body-care-ritual",
        "category": "beauty",
        "sub_category": "beauty",
        "cluster": "skincare-led-beauty",
        "season": "all",
        "buying_intent": True,
        "target_keyword": "best clean botanical body wash and body oil routine",
        "topic": "Clean Botanical Body Care Guide: pH-Balanced Washes, Exfoliation, and Body Oils",
        "query": "minimalist luxury botanical body oil bottle bathroom editorial",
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
        published_topic_ids = set()
        for art in articles:
            tid = str(art.get("evergreen_topic_id", "")).strip()
            if tid:
                published_topic_ids.add(tid)
            aid = str(art.get("id", "")).strip()
            m_tid = re.match(r"^evergreen-\d{4}-\d{2}-\d{2}-(.+)$", aid)
            if m_tid:
                published_topic_ids.add(m_tid.group(1))
        candidates = [t for t in EVERGREEN_TOPICS if t["id"] not in published_topic_ids] or EVERGREEN_TOPICS
        scored_candidates: List[tuple[float, Dict[str, Any]]] = []
        for entry in candidates:
            score = 0.0
            entry_season = str(entry.get("season", "all")).lower()
            if entry_season == current_season:
                score += 5.0
            elif entry_season == "all":
                score += 3.0
            if entry.get("buying_intent"):
                score += 4.0
            entry_sub = str(entry.get("sub_category", "")).strip().lower()
            if entry_sub and published_sub_counts.get(entry_sub, 0) < 6:
                score += 2.0
            scored_candidates.append((score, entry))
        best_topic_score = max(s for s, _ in scored_candidates)
        top_candidates = [e for s, e in scored_candidates if s == best_topic_score]
        day_idx = datetime.now(timezone.utc).timetuple().tm_yday
        topic_meta = top_candidates[day_idx % len(top_candidates)]

    category = topic_meta["category"]
    sub_category = topic_meta.get("sub_category", "")
    cluster = str(topic_meta.get("cluster", "")).strip()
    buying_intent = bool(topic_meta.get("buying_intent", False))
    evergreen_topic_id = str(topic_meta.get("id", category)).strip()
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
        else "Include 4 search-friendly U.S. buyer FAQ question-and-answer pairs."
    )

    if buying_intent:
        structure_block = """- Structure body_html with clear <h2> headings covering:
  1) What to Look For Before Buying
  2) Key Styles & Formulation Breakdown
  3) Who It's Best For
  4) Editor Buying Checklist (using <ul><li><strong>...</strong> ...</li></ul>)
- Include ONE memorable <blockquote> pull-quote.
- Do NOT fabricate specific prices, discounts, promo codes, or external URLs (real curated product links are inserted separately)."""
        word_target = "strictly between 850 and 1,050 words"
    else:
        structure_block = """- Structure body_html with 4-5 clear <h2> headings, bulleted styling/care edits (<ul><li><strong>...</strong> ...</li></ul>), and ONE memorable <blockquote> pull-quote."""
        word_target = "strictly between 800 and 1,050 words"

    prompt = f"""You are Senior Style & Editorial Director at "{BRAND_NAME}" ({SITE_URL}), a luxury fashion, beauty, runway & culture magazine.
Topic: {topic_meta['topic']}
Section: {category}
Target Long-Tail Keyword: {target_keyword or topic_meta['topic']}{secondary_guidance}

Write an authoritative, timeless evergreen editorial {'buying ' if buying_intent else ''}guide {word_target}.
Requirements:
- Poised U.S. luxury fashion magazine journalism voice—precise fabric, tailoring, formulation, and styling guidance with zero fluff.
- NEVER mention competitor magazine names or unrelated websites in the text.
- NEVER use AI clichés ("in today's fast-paced world", "delve into", "tapestry", "game-changer", "unlock the secrets", "in conclusion", "look no further", "elevate your").
{structure_block}
- {faq_guidance}

Return strictly JSON:
{{
  "title": "Chic SEO-friendly magazine headline (52-80 chars)",
  "excerpt": "Compelling 1-2 sentence editorial deck (125-165 chars)",
  "takeaways": ["Concise takeaway 1", "Concise takeaway 2", "Concise takeaway 3"],
  "body_html": "<p>...</p><h2>...</h2><blockquote>...</blockquote>...",
  "faqs": [
    {{"question": "Specific fashion or beauty buyer question?", "answer": "Direct 1-3 sentence authoritative answer."}}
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
    if cluster:
        article_record["cluster"] = cluster
    if buying_intent:
        article_record["buying_intent"] = True
    if evergreen_topic_id:
        article_record["evergreen_topic_id"] = evergreen_topic_id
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
