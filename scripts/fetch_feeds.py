"""Fetch verified international Fashion, Beauty, Runway, Culture & Shopping RSS/Atom feeds via feedparser,
deduplicate events across sources, classify into PickStyleGo's 6 editorial sections, and persist to data/articles.json."""

from __future__ import annotations

import concurrent.futures
import difflib
import hashlib
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Any, Dict, List, Optional, Set, Tuple

import feedparser
import requests
from bs4 import BeautifulSoup

from config import ARTICLES_JSON, DRAFT_ARTICLES_JSON

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)
BOT_UA = "PickStyleGoEditorialBot/1.0 (+https://pickstylego.com)"

FASHION_RSS_FEEDS: List[Dict[str, str]] = [
    # --- GROUP 1: Fashion & Industry ---
    {
        "name": "Fashionista",
        "url": "https://fashionista.com/.rss/excerpt/",
        "default_category": "fashion",
        "sub_category": "fashion",
        "tier": "core",
        "group": "1-fashion",
    },
    {
        "name": "Who What Wear",
        "url": "https://www.whowhatwear.com/feeds.xml",
        "default_category": "fashion",
        "sub_category": "fashion",
        "tier": "core",
        "group": "1-fashion",
    },
    {
        "name": "WWD Fashion",
        "url": "https://wwd.com/feed/",
        "default_category": "fashion",
        "sub_category": "fashion",
        "tier": "core",
        "group": "1-fashion",
    },
    {
        "name": "Harper's Bazaar",
        "url": "https://www.harpersbazaar.com/rss/all.xml/",
        "default_category": "fashion",
        "sub_category": "fashion",
        "tier": "core",
        "group": "1-fashion",
    },
    {
        "name": "Vogue",
        "url": "https://www.vogue.com/feed/rss",
        "default_category": "fashion",
        "sub_category": "fashion",
        "tier": "core",
        "group": "1-fashion",
    },
    # --- GROUP 2: Runway & Luxury ---
    {
        "name": "Marie Claire",
        "url": "https://www.marieclaire.com/feeds.xml",
        "default_category": "runway",
        "sub_category": "runway",
        "tier": "core",
        "group": "2-runway",
    },
    {
        "name": "Google News: Paris & Milan Runway",
        "url": "https://news.google.com/rss/search?q=(%22Paris+Fashion+Week%22+OR+%22Milan+Fashion+Week%22+OR+%22haute+couture%22+OR+%22runway+collection%22)+when:7d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "runway",
        "sub_category": "runway",
        "tier": "core",
        "group": "2-runway",
    },
    {
        "name": "Google News: Luxury Street Style",
        "url": "https://news.google.com/rss/search?q=(%22street+style%22+OR+%22luxury+fashion%22+OR+%22creative+director%22)+when:5d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "fashion",
        "sub_category": "fashion",
        "tier": "core",
        "group": "1-fashion",
    },
    # --- GROUP 3: Beauty & Skincare ---
    {
        "name": "Allure",
        "url": "https://www.allure.com/feed/rss",
        "default_category": "beauty",
        "sub_category": "beauty",
        "tier": "core",
        "group": "3-beauty",
    },
    {
        "name": "Google News: Beauty & Skincare Edit",
        "url": "https://news.google.com/rss/search?q=(%22dermatologist+skincare%22+OR+%22makeup+artist+tip%22+OR+%22hair+trend%22)+when:5d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "beauty",
        "sub_category": "beauty",
        "tier": "core",
        "group": "3-beauty",
    },
    {
        "name": "Google News: Luxury Beauty & Fragrance",
        "url": "https://news.google.com/rss/search?q=(%22skincare+trend%22+OR+%22runway+makeup%22+OR+%22luxury+fragrance%22)+when:5d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "beauty",
        "sub_category": "beauty",
        "tier": "core",
        "group": "3-beauty",
    },
    # --- GROUP 4: Style & Streetwear ---
    {
        "name": "The Zoe Report",
        "url": "https://www.thezoereport.com/rss",
        "default_category": "style",
        "sub_category": "style",
        "tier": "core",
        "group": "4-style",
    },
    {
        "name": "Highsnobiety",
        "url": "https://www.highsnobiety.com/feeds/rss",
        "default_category": "style",
        "sub_category": "style",
        "tier": "core",
        "group": "4-style",
    },
    {
        "name": "Refinery29",
        "url": "https://www.refinery29.com/en-us/rss.xml",
        "default_category": "style",
        "sub_category": "style",
        "tier": "extended",
        "group": "4-style",
    },
    # --- GROUP 5: Culture & Art ---
    {
        "name": "Dazed Digital",
        "url": "https://www.dazeddigital.com/rss",
        "default_category": "culture",
        "sub_category": "culture",
        "tier": "extended",
        "group": "5-culture",
    },
    {
        "name": "Google News: Fashion Exhibitions & Culture",
        "url": "https://news.google.com/rss/search?q=(%22fashion+exhibition%22+OR+%22Met+Gala%22+OR+%22costume+institute%22+OR+%22fashion+cinema%22)+when:7d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "culture",
        "sub_category": "culture",
        "tier": "extended",
        "group": "5-culture",
    },
    # --- GROUP 6: Shopping & Market Edits ---
    {
        "name": "Coveteur",
        "url": "https://coveteur.com/feed",
        "default_category": "shopping",
        "sub_category": "shopping",
        "tier": "core",
        "group": "6-shopping",
    },
    {
        "name": "Google News: Designer Bags & Tailoring Edit",
        "url": "https://news.google.com/rss/search?q=(%22it+bag%22+OR+%22capsule+wardrobe%22+OR+%22designer+handbag%22+OR+%22tailored+coat%22)+when:7d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "shopping",
        "sub_category": "shopping",
        "tier": "core",
        "group": "6-shopping",
    },
    # --- GROUP 7: Celebrity Style & Red Carpet ---
    {
        "name": "Google News: Celebrity Style & Red Carpet",
        "url": "https://news.google.com/rss/search?q=(%22celebrity+style%22+OR+%22red+carpet+fashion%22+OR+%22spotted+wearing%22+OR+%22best+dressed%22)+when:5d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "celebrity",
        "sub_category": "celebrity",
        "tier": "core",
        "group": "7-celebrity",
    },
    {
        "name": "Google News: What Stars Wore",
        "url": "https://news.google.com/rss/search?q=(%22wore+a%22+OR+%22red+carpet+gown%22+OR+%22Met+Gala%22+OR+%22premiere+look%22)+fashion+when:5d&hl=en-US&gl=US&ceid=US:en",
        "default_category": "celebrity",
        "sub_category": "celebrity",
        "tier": "core",
        "group": "7-celebrity",
    },
]

# Keep backward-compatible alias if any external script references US_RSS_FEEDS
US_RSS_FEEDS = FASHION_RSS_FEEDS

BEAUTY_KEYWORDS = {
    "beauty", "skincare", "makeup", "lipstick", "serum", "fragrance", "perfume",
    "hair", "manicure", "facial", "spf", "retinol", "hydrating", "blush",
}
RUNWAY_KEYWORDS = {
    "runway", "couture", "paris", "milan", "fw", "ss26", "ss27", "aw26",
    "collection", "catwalk", "atelier", "front", "backstage", "show",
}
SHOPPING_KEYWORDS = {
    "shop", "buy", "bag", "tote", "loafers", "heels", "boots", "coat",
    "capsule", "investment", "wardrobe", "edit", "sale", "price",
}
CULTURE_KEYWORDS = {
    "exhibition", "museum", "film", "cinema", "book", "art", "gallery",
    "red", "carpet", "festival", "music", "award", "retrospective",
}

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "for",
    "from", "has", "have", "how", "in", "into", "is", "it", "its", "more",
    "new", "not", "of", "on", "or", "out", "over", "should", "that", "the",
    "their", "this", "to", "up", "us", "was", "what", "when", "why", "will",
    "with", "you", "your", "after", "about", "all", "says", "said",
}

OFF_NICHE_TERMS = (
    "crypto", "bitcoin", "stock market", "earnings", "senate", "congress",
    "tariff", "quarterback", "nfl", "nba", "mlb", "recall", "dog food",
    "cat litter", "pet food", "fda recall",
)


def _clean_text(raw: str) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(unescape(raw), "html.parser")
    return re.sub(r"\s+", " ", soup.get_text(" ")).strip()


def _strip_source_suffix(title: str) -> str:
    """Strip Google News trailing ' - Publisher' suffix for accurate event dedup."""
    if " - " in title:
        head, tail = title.rsplit(" - ", 1)
        if len(head) >= 24 and len(tail.split()) <= 6:
            return head.strip()
    return title.strip()


def _normalize_title_signature(title: str) -> Tuple[str, Set[str]]:
    base = _strip_source_suffix(title).lower()
    norm_str = re.sub(r"[^a-z0-9\s]", " ", base)
    norm_str = re.sub(r"\s+", " ", norm_str).strip()
    tokens = {w for w in norm_str.split() if len(w) >= 3 and w not in STOPWORDS}
    return norm_str, tokens


def _is_duplicate_event(
    cand_norm: str,
    cand_tokens: Set[str],
    existing_sigs: List[Tuple[str, Set[str]]],
) -> bool:
    for ex_norm, ex_tokens in existing_sigs:
        if not ex_norm:
            continue
        if cand_norm == ex_norm:
            return True
        if len(cand_tokens) >= 3 and len(ex_tokens) >= 3:
            union = cand_tokens | ex_tokens
            if union and (len(cand_tokens & ex_tokens) / len(union)) >= 0.55:
                return True
        if len(cand_norm) >= 20 and len(ex_norm) >= 20:
            if difflib.SequenceMatcher(None, cand_norm, ex_norm).ratio() >= 0.78:
                return True
    return False


def _is_stub_title(title: str) -> bool:
    cleaned = title.strip()
    if len(cleaned) < 24 or len(cleaned.split()) < 4:
        return True
    lower = cleaned.lower()
    if lower.startswith(("watch:", "video:", "quiz:", "poll:", "sponsored:")):
        return True
    return False


def _is_off_niche_title(title: str) -> bool:
    lower = (title or "").lower()
    return any(term in lower for term in OFF_NICHE_TERMS)


def _classify_item(
    title: str, summary: str, feed_meta: Dict[str, str]
) -> Tuple[str, str]:
    """Return (category, sub_category) aligned with PickStyleGo's 6 fashion sections."""
    default_cat = feed_meta.get("default_category", "fashion")
    tokens = set(re.findall(r"[a-z]+", f"{title} {summary}".lower()))

    if tokens & BEAUTY_KEYWORDS:
        return "beauty", "beauty"
    if tokens & RUNWAY_KEYWORDS and default_cat in ("fashion", "runway"):
        return "runway", "runway"
    if tokens & SHOPPING_KEYWORDS and default_cat in ("fashion", "shopping", "style"):
        return "shopping", "shopping"
    if tokens & CULTURE_KEYWORDS and default_cat in ("culture", "fashion"):
        return "culture", "culture"

    return default_cat, feed_meta.get("sub_category", default_cat)


def _parse_pub_date(entry: Any) -> str:
    for key in ("published", "updated", "pubDate"):
        raw = getattr(entry, key, None) or entry.get(key)
        if not raw:
            continue
        try:
            dt = parsedate_to_datetime(str(raw))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            try:
                dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except Exception:
                continue
    struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if struct:
        try:
            dt = datetime(*struct[:6], tzinfo=timezone.utc)
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:72].strip("-") or "pickstylego-story"


def _load_json_list(path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _fetch_single_feed(
    feed_meta: Dict[str, str], max_per_feed: int
) -> Dict[str, Any]:
    url = feed_meta["url"]
    ua_list = [BOT_UA] if feed_meta.get("ua_mode") == "bot" else [BROWSER_UA, BOT_UA]
    last_err = ""
    resp: Optional[requests.Response] = None

    for ua in ua_list:
        try:
            r = requests.get(
                url,
                headers={
                    "User-Agent": ua,
                    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*;q=0.8",
                },
                timeout=10,
                allow_redirects=True,
            )
            if r.status_code == 200:
                resp = r
                break
            last_err = f"HTTP {r.status_code}"
        except Exception as exc:
            last_err = type(exc).__name__

    if resp is None or resp.status_code != 200:
        return {"feed": feed_meta, "ok": False, "status": last_err or "error", "items": []}

    parsed = feedparser.parse(resp.content)
    entries = getattr(parsed, "entries", []) or []
    if not entries:
        return {"feed": feed_meta, "ok": False, "status": "HTTP 200 (0 entries)", "items": []}

    items: List[Dict[str, Any]] = []
    for entry in entries[: max_per_feed * 3]:
        raw_title = _clean_text(entry.get("title", ""))
        title = _strip_source_suffix(raw_title) if "news.google.com" in url else raw_title
        link = (entry.get("link") or "").strip()
        raw_desc = (
            entry.get("summary")
            or entry.get("description")
            or (entry.get("content", [{}])[0].get("value", "") if entry.get("content") else "")
        )
        desc = _clean_text(raw_desc)
        if not title or not link or _is_stub_title(title) or _is_off_niche_title(title):
            continue
        cat, sub_cat = _classify_item(title, desc, feed_meta)
        items.append(
            {
                "title": title,
                "link": link,
                "summary": desc[:600],
                "published_at": _parse_pub_date(entry),
                "source_name": feed_meta["name"],
                "category": cat,
                "sub_category": sub_cat,
                "tier": feed_meta["tier"],
                "group": feed_meta["group"],
            }
        )
        if len(items) >= max_per_feed:
            break

    return {
        "feed": feed_meta,
        "ok": len(entries) > 0,
        "status": f"HTTP 200 ({len(entries)} raw)",
        "items": items,
    }


def run_fetch(max_per_feed: int = 3) -> int:
    articles = _load_json_list(ARTICLES_JSON)
    drafts = _load_json_list(DRAFT_ARTICLES_JSON)

    known_urls: Set[str] = {
        a.get("source_url") for a in (articles + drafts) if a.get("source_url")
    }
    existing_sigs: List[Tuple[str, Set[str]]] = []
    for a in articles + drafts:
        for t in (a.get("raw_title", ""), a.get("title", "")):
            if t:
                existing_sigs.append(_normalize_title_signature(t))

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(lambda f: _fetch_single_feed(f, max_per_feed), FASHION_RSS_FEEDS)
        )

    live_feeds = 0
    dedup_skipped = 0
    added = 0
    group_stats: Dict[str, Tuple[int, int]] = {}

    for res in results:
        feed = res["feed"]
        grp = feed["group"]
        ok_cnt, tot_cnt = group_stats.get(grp, (0, 0))
        tot_cnt += 1
        if res["ok"]:
            live_feeds += 1
            ok_cnt += 1
        else:
            print(f"[fetch_feeds] WARN {feed['name']} ({grp}): {res['status']}")
        group_stats[grp] = (ok_cnt, tot_cnt)

        for entry in res["items"]:
            if entry["link"] in known_urls:
                dedup_skipped += 1
                continue
            cand_norm, cand_tokens = _normalize_title_signature(entry["title"])
            if _is_duplicate_event(cand_norm, cand_tokens, existing_sigs):
                dedup_skipped += 1
                continue

            item_hash = hashlib.sha256(entry["link"].encode("utf-8")).hexdigest()[:8]
            articles.append(
                {
                    "id": f"rss-{item_hash}",
                    "raw_title": entry["title"],
                    "title": entry["title"],
                    "slug": _slugify(entry["title"]),
                    "category": entry["category"],
                    "sub_category": entry["sub_category"],
                    "tier": entry["tier"],
                    "group": entry["group"],
                    "status": "queued",
                    "is_evergreen": False,
                    "raw_summary": entry["summary"],
                    "excerpt": entry["summary"][:220],
                    "body_html": "",
                    "source_name": entry["source_name"],
                    "source_url": entry["link"],
                    "published_at": entry["published_at"],
                    "image_local": "",
                    "image_alt": entry["title"],
                    "media_credit_html": "",
                }
            )
            known_urls.add(entry["link"])
            existing_sigs.append((cand_norm, cand_tokens))
            added += 1

    ARTICLES_JSON.write_text(
        json.dumps(articles, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    grp_summary = ", ".join(
        f"{g}: {group_stats[g][0]}/{group_stats[g][1]}" for g in sorted(group_stats)
    )
    print(f"[fetch_feeds] Live HTTP 200 RSS feeds: {live_feeds}/{len(FASHION_RSS_FEEDS)} ({grp_summary})")
    print(
        f"[fetch_feeds] Added {added} new queued articles "
        f"(dedup_skipped={dedup_skipped}). Total stored: {len(articles)}"
    )
    return added


if __name__ == "__main__":
    run_fetch()
