"""Build static HTML pages (ELLE-inspired luxury fashion editorial layout for PickStyleGo), XML sitemaps, RSS 2.0 feed.xml, and data/news.json."""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import datetime, timezone
from email.utils import format_datetime
from typing import Any, Dict, List, Tuple
from urllib.parse import quote_plus
from xml.sax.saxutils import escape as xml_escape

from PIL import Image

from config import (
    ARTICLES_DIR,
    ARTICLES_JSON,
    BASE_DIR,
    BRAND_NAME,
    CONTACT_EMAIL,
    GA4_MEASUREMENT_ID,
    GTM_CONTAINER_ID,
    GOATCOUNTER_SITE,
    NEWS_JSON,
    PRODUCTS_JSON,
    SITE_URL,
    SKIMLINKS_PUBLISHER_ID,
    STORE_URL,
)

BRAND_DISPLAY = (BRAND_NAME or "PickStyleGo").strip().upper()

GOOGLE_FONTS_HTML = """  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Bodoni+Moda:ital,opsz,wght@0,6..96,400;0,6..96,600;0,6..96,700;0,6..96,900;1,6..96,400&family=Cormorant+Garamond:ital,wght@0,400;0,600;1,400;1,600&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">"""

PWA_HEAD_HTML = """  <link rel="manifest" href="/manifest.json">
  <meta name="theme-color" content="#000000">
  <link rel="apple-touch-icon" href="/assets/images/icon-192.png">
  <meta name="p:domain_verify" content="ce48affb3ebb8d0899dfbd923aecff8e"/>
  <meta name="google-site-verification" content="FwbDuSEy5GMb3J1q4-npPg4UKwcm_AJHNs5OKg4vgCo" />"""

TOPIC_PAGES: List[Dict[str, str]] = [
    {
        "slug": "fashion",
        "path": "/fashion.html",
        "label": "Fashion",
        "category": "fashion",
        "title": "Fashion",
        "subtitle": "The season's defining silhouettes, street-style dispatches, and wardrobe architecture.",
    },
    {
        "slug": "celebrity",
        "path": "/celebrity.html",
        "label": "Celebrity Style",
        "category": "celebrity",
        "title": "Celebrity Style",
        "subtitle": "Red carpet dispatches, street-style sightings, and what Hollywood's best-dressed icons are wearing now.",
    },
    {
        "slug": "beauty",
        "path": "/beauty.html",
        "label": "Beauty",
        "category": "beauty",
        "title": "Beauty",
        "subtitle": "Backstage skin prep, modern fragrance notes, and minimalist makeup reports.",
    },
    {
        "slug": "runway",
        "path": "/runway.html",
        "label": "Runway",
        "category": "runway",
        "title": "Runway",
        "subtitle": "Front-row reviews from Paris, Milan, New York, and London collections.",
    },
    {
        "slug": "culture",
        "path": "/culture.html",
        "label": "Culture",
        "category": "culture",
        "title": "Culture",
        "subtitle": "Cinema, art exhibitions, design houses, and the voices shaping modern taste.",
    },
    {
        "slug": "shopping",
        "path": "/shopping.html",
        "label": "Shopping",
        "category": "shopping",
        "title": "Shopping",
        "subtitle": "Editor-vetted investment pieces, tailoring staples, and curated seasonal edits.",
    },
    {
        "slug": "style",
        "path": "/style.html",
        "label": "Style",
        "category": "style",
        "title": "Style",
        "subtitle": "Personal uniform studies, off-duty dressing, and timeless accessory styling.",
    },
]

TOPIC_MAP = {t["slug"]: t for t in TOPIC_PAGES}


def _build_minified_css() -> str:
    """Minify assets/css/style.css -> assets/css/style.min.css and return 8-char hash."""
    src = BASE_DIR / "assets" / "css" / "style.css"
    dst = BASE_DIR / "assets" / "css" / "style.min.css"
    try:
        raw = src.read_text(encoding="utf-8")
    except OSError:
        return "1"
    stripped = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
    collapsed = re.sub(r"\s+", " ", stripped).strip()
    minified = re.sub(r"\s*([{}:;,])\s*", r"\1", collapsed).replace(";}", "}")
    dst.write_text(minified, encoding="utf-8")
    return hashlib.md5(minified.encode("utf-8")).hexdigest()[:8]


def _css_version() -> str:
    min_path = BASE_DIR / "assets" / "css" / "style.min.css"
    if min_path.exists():
        try:
            return hashlib.md5(min_path.read_bytes()).hexdigest()[:8]
        except OSError:
            pass
    return _build_minified_css()


def _css_href() -> str:
    return f"/assets/css/style.min.css?v={_css_version()}"


def _asset_url(rel_path: str) -> str:
    disk_path = BASE_DIR / rel_path.lstrip("/")
    try:
        h = hashlib.sha256(disk_path.read_bytes()).hexdigest()[:8]
        return f"{rel_path}?v={h}"
    except OSError:
        return f"{rel_path}?v=1"


def _plain_text(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", "", html.unescape(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip()


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s[:72].strip("-") or "story"


def _stable_hash6(article: Dict[str, Any]) -> str:
    seed = f"{article.get('id', '')}|{article.get('slug', '')}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:6]


def _parse_dt(iso_str: str) -> datetime:
    try:
        dt = datetime.fromisoformat((iso_str or "").replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return datetime.now(timezone.utc)


def _reading_time_minutes(body_html: str) -> int:
    text = re.sub(r"<[^>]+>", " ", body_html or "")
    words = len(text.split())
    return max(2, round(words / 210))


CELEBRITY_STYLE_RE = re.compile(
    r"\b("
    r"red carpet|met gala|oscars|academy awards|cannes|golden globes|emmys|grammys|"
    r"premiere|celebrity style|spotted wearing|best[- ]dressed|what\s+[a-z\s]{2,24}\s+wore|"
    r"angelina jolie|zendaya|hailey bieber|bella hadid|kendall jenner|gigi hadid|"
    r"taylor swift|rihanna|sabrina carpenter|jennifer lawrence|margot robbie|"
    r"timoth[eé]e chalamet|anne hathaway|dua lipa|elle fanning|princess of wales|"
    r"kate middleton|meghan markle|camille rowe|bianca censori|selena gomez|"
    r"emma stone|sydney sweeney|dakota johnson|kaia gerber|blackpink|jennie|lisa|ros[eé]|"
    r"front row|movie premiere|after[- ]party|street[- ]style sighting"
    r")\b",
    flags=re.IGNORECASE,
)


def _resolve_sub_category(art: Dict[str, Any]) -> str:
    sub = str(art.get("sub_category") or "").strip().lower()
    cat = str(art.get("category") or "").strip().lower()
    if sub == "celebrity" or cat == "celebrity":
        return "celebrity"
    art_id_low = str(art.get("id") or "").strip().lower()
    if (
        not art_id_low.startswith(("shopmy-", "evergreen-"))
        and not art.get("buying_intent")
    ):
        celeb_hay = f"{art.get('title', '')} {art.get('excerpt', '')}"
        if CELEBRITY_STYLE_RE.search(celeb_hay):
            return "celebrity"
    if sub in TOPIC_MAP:
        return sub
    if cat in TOPIC_MAP:
        return cat
    return "fashion"


def _topic_meta_for(sub_cat: str) -> Dict[str, str]:
    return TOPIC_MAP.get(sub_cat, TOPIC_PAGES[0])


def _ensure_webp_for_local_image(img_local: str) -> str:
    if not img_local or not img_local.startswith("/"):
        return ""
    src_disk = BASE_DIR / img_local.lstrip("/")
    if not src_disk.is_file():
        return ""
    if src_disk.suffix.lower() == ".webp":
        return img_local
    webp_disk = src_disk.with_suffix(".webp")
    webp_url = "/" + str(webp_disk.relative_to(BASE_DIR)).replace("\\", "/")
    if not webp_disk.exists():
        try:
            with Image.open(src_disk) as im:
                im.convert("RGB").save(webp_disk, format="WEBP", quality=82, method=6)
        except Exception:
            return ""
    return webp_url


def _resolve_image_src(item: Dict[str, Any]) -> str:
    img_local = str(item.get("image_local") or "").strip()
    if img_local.startswith("/") and (BASE_DIR / img_local.lstrip("/")).is_file():
        return img_local
    img_url = str(item.get("image_url") or "").strip()
    if img_url.startswith(("http://", "https://", "/")):
        return img_url
    return ""


def _absolute_image_url(item: Dict[str, Any]) -> str:
    src = _resolve_image_src(item)
    if not src:
        return f"{SITE_URL}/assets/images/icon-512.png"
    if src.startswith(("http://", "https://")):
        return src
    return f"{SITE_URL}{src}"


def _picture_img_html(
    img_src: str,
    alt_text: str,
    eager: bool = False,
) -> str:
    if not img_src:
        return ""
    loading_attr = 'loading="eager" fetchpriority="high"' if eager else 'loading="lazy"'
    alt_esc = html.escape(alt_text)
    if img_src.startswith("/"):
        webp_local = _ensure_webp_for_local_image(img_src)
        if webp_local:
            return (
                "<picture>"
                f'<source srcset="{html.escape(webp_local)}" type="image/webp">'
                f'<img src="{html.escape(img_src)}" alt="{alt_esc}" {loading_attr} decoding="async">'
                "</picture>"
            )
    return f'<img src="{html.escape(img_src)}" alt="{alt_esc}" {loading_attr} decoding="async">'


def _hero_preload_html(img_src: str) -> str:
    if not img_src:
        return ""
    if img_src.startswith("/"):
        webp_local = _ensure_webp_for_local_image(img_src)
        if webp_local:
            return f'  <link rel="preload" as="image" href="{html.escape(webp_local)}" type="image/webp" fetchpriority="high">\n'
    return f'  <link rel="preload" as="image" href="{html.escape(img_src)}" fetchpriority="high">\n'


def _analytics_meta() -> str:
    gtm = html.escape(GTM_CONTAINER_ID or "")
    ga4 = html.escape(GA4_MEASUREMENT_ID or "")
    gc = html.escape(GOATCOUNTER_SITE or "")
    return (
        f'  <meta name="gtm-id" content="{gtm}">\n'
        f'  <meta name="ga4-id" content="{ga4}">\n'
        f'  <meta name="goatcounter-site" content="{gc}">\n'
        f'  <script defer src="{_asset_url("/assets/js/analytics.js")}"></script>'
    )


def _header_html(active_slug: str = "") -> str:
    nav_links = "\n        ".join(
        f'<a href="{t["path"]}" class="{"active" if active_slug == t["slug"] else ""}">{html.escape(t["label"])}</a>'
        for t in TOPIC_PAGES
    )
    mobile_links = "\n        ".join(
        f'<a href="{t["path"]}">{html.escape(t["label"])}</a>'
        for t in TOPIC_PAGES
    )
    return f"""<div class="top-promo-bar">THE WINTER ISSUE &middot; <a href="/shopping.html" style="color:#FFFFFF;text-decoration:underline;text-underline-offset:3px;">SHOP THE EDIT</a> &middot; <a href="https://shopmy.us/shop/doanhongson1593gmailcom" target="_blank" rel="noopener noreferrer sponsored" style="color:#C4A872;font-weight:700;text-decoration:none;">SHOPMY STOREFRONT &rarr;</a></div>
<header class="site-header">
  <div class="masthead-top">
    <div class="container masthead-top-inner">
      <div class="masthead-left">
        <button id="coda-menu-btn" class="icon-btn" type="button" aria-expanded="false" aria-controls="coda-mobile-drawer" aria-label="Open menu">
          <span>&#9776;</span><span>MENU</span>
        </button>
        <button id="coda-search-btn" class="icon-btn" type="button" aria-expanded="false" aria-controls="coda-search-drawer" aria-label="Search">
          <span>&#9906;</span><span>SEARCH</span>
        </button>
        <span class="edition-tag">US EDITION</span>
      </div>
      <div class="masthead-center">
        <a class="brand-wordmark" href="/">{html.escape(BRAND_DISPLAY)}</a>
        <span class="brand-subline">FASHION &middot; BEAUTY &middot; CULTURE</span>
      </div>
      <div class="masthead-right">
        <a class="nav-shop-link" href="/shopping.html">SHOP</a>
        <a class="btn-subscribe" href="#newsletter">SUBSCRIBE</a>
      </div>
    </div>
  </div>
  <nav class="masthead-nav" aria-label="Primary sections">
    <div class="container nav-links">
      {nav_links}
    </div>
  </nav>
  <div id="coda-search-drawer" class="header-drawer" hidden>
    <div class="container">
      <div class="search-drawer-form">
        <input id="site-search-input" type="search" placeholder="Search designers, beauty, runway, style..." autocomplete="off" aria-label="Search PickStyleGo">
        <div id="site-search-results" class="search-results" hidden></div>
      </div>
    </div>
  </div>
  <div id="coda-mobile-drawer" class="header-drawer" hidden>
    <div class="container mobile-nav-list">
      {mobile_links}
      <a href="https://shopmy.us/shop/doanhongson1593gmailcom" target="_blank" rel="noopener noreferrer sponsored">ShopMy Storefront</a>
      <a href="/about.html">About</a>
    </div>
  </div>
</header>"""


def _footer_html() -> str:
    year = datetime.now(timezone.utc).year
    return f"""<footer class="site-footer">
  <div class="container">
    <div class="footer-top-row">
      <a class="footer-brand" href="/">{html.escape(BRAND_DISPLAY)}</a>
      <div class="footer-socials" aria-label="{html.escape(BRAND_DISPLAY)} Social Channels">
        <a class="footer-social-link" href="https://www.tiktok.com/@pickstylego" target="_blank" rel="noopener noreferrer" aria-label="TikTok">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-5.2 1.74 2.89 2.89 0 0 1 2.31-4.64 2.93 2.93 0 0 1 .88.13V9.4a6.84 6.84 0 0 0-1-.05A6.33 6.33 0 0 0 5 20.1a6.34 6.34 0 0 0 10.86-4.43v-7a8.16 8.16 0 0 0 4.77 1.52v-3.4a4.85 4.85 0 0 1-1-.1z"/></svg>
        </a>
        <a class="footer-social-link" href="https://www.youtube.com/channel/UC4kICwwJM7z_Cr3MTcWROeQ" target="_blank" rel="noopener noreferrer" aria-label="YouTube">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M23.5 6.19a3.02 3.02 0 0 0-2.12-2.14C19.5 3.5 12 3.5 12 3.5s-7.5 0-9.38.55A3.02 3.02 0 0 0 .5 6.19 31.6 31.6 0 0 0 0 12a31.6 31.6 0 0 0 .5 5.81 3.02 3.02 0 0 0 2.12 2.14c1.88.55 9.38.55 9.38.55s7.5 0 9.38-.55a3.02 3.02 0 0 0 2.12-2.14A31.6 31.6 0 0 0 24 12a31.6 31.6 0 0 0-.5-5.81zM9.75 15.02V8.98L15.5 12z"/></svg>
        </a>
        <a class="footer-social-link" href="https://www.facebook.com/profile.php?id=61597554517659" target="_blank" rel="noopener noreferrer" aria-label="Facebook">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M14 13.5h2.5l1-4H14v-2c0-1.03 0-2 2-2h1.5V2.14c-.326-.043-1.557-.14-2.857-.14C11.928 2 10 3.657 10 6.7v2.8H7v4h3V22h4z"/></svg>
        </a>
        <a class="footer-social-link" href="https://www.instagram.com/pickstylego2026/" target="_blank" rel="noopener noreferrer" aria-label="Instagram">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="2" y="2" width="20" height="20" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none"/></svg>
        </a>
        <a class="footer-social-link" href="https://www.pinterest.com/pickstylegomag/" target="_blank" rel="noopener noreferrer" aria-label="Pinterest">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12.017 0C5.396 0 .029 5.367.029 11.987c0 5.079 3.158 9.417 7.618 11.162-.105-.949-.199-2.403.041-3.439.219-.937 1.406-5.957 1.406-5.957s-.359-.72-.359-1.781c0-1.668.967-2.914 2.171-2.914 1.023 0 1.518.769 1.518 1.69 0 1.029-.655 2.568-.994 3.995-.283 1.194.599 2.169 1.777 2.169 2.133 0 3.772-2.249 3.772-5.495 0-2.873-2.064-4.882-5.012-4.882-3.414 0-5.418 2.561-5.418 5.207 0 1.031.397 2.138.893 2.738a.36.36 0 0 1 .083.345l-.333 1.36c-.053.22-.174.267-.402.161-1.499-.698-2.436-2.889-2.436-4.649 0-3.785 2.75-7.262 7.929-7.262 4.163 0 7.398 2.967 7.398 6.931 0 4.136-2.607 7.464-6.227 7.464-1.216 0-2.359-.632-2.75-1.378l-.748 2.853c-.271 1.043-1.002 2.35-1.492 3.146C9.57 23.812 10.763 24 12.017 24c6.624 0 11.99-5.367 11.99-11.988C24.007 5.367 18.641 0 12.017 0z"/></svg>
        </a>
      </div>
    </div>

    <div class="footer-links-grid">
      <a href="#newsletter">Newsletter</a>
      <a href="mailto:{html.escape(CONTACT_EMAIL)}">Contact Us</a>
      <a href="/fashion.html">Fashion</a>
      <a href="/runway.html">Runway</a>

      <a href="/sitemap.xml">Site Map</a>
      <a href="/editorial-policy.html">Editorial Standards</a>
      <a href="/beauty.html">Beauty</a>
      <a href="/style.html">Style</a>

      <a href="/about.html">About {html.escape(BRAND_DISPLAY)}</a>
      <a href="#newsletter">Subscribe</a>
      <a href="/culture.html">Culture</a>
      <a href="/shopping.html">Shopping</a>
    </div>

    <div class="footer-publisher-lockup">
      <div class="footer-publisher-name">{html.escape(BRAND_DISPLAY)}</div>
      <div class="footer-publisher-sub">FASHION &amp; LUXURY<br>DIGITAL COLLECTION</div>
    </div>

    <div class="footer-disclosures">
      <p>A Part of {html.escape(BRAND_DISPLAY)} Digital Media</p>
      <p>We may earn commission from links on this page, but we only recommend products and stories selected independently by our editors.</p>
      <p>With our commitment to publishing engaging, quality content, we may use AI tools to help source ideas, edit and transform our content, and assist in creating dynamic new experiences. All uses of AI are subject to human editorial oversight.</p>
      <p>&copy;{year} {html.escape(BRAND_DISPLAY)} Digital Media. All Rights Reserved.</p>
    </div>

    <div class="footer-legal-row">
      <a href="/privacy.html">Privacy Notice</a>
      <a href="/editorial-policy.html">Editorial Policy</a>
      <a href="/dmca.html">DMCA &amp; Credits</a>
      <a href="/feed.xml">RSS Feed</a>
      <a href="/sitemap.xml">Site Map</a>
    </div>
    <div>
      <button class="cookies-btn" type="button" onclick="window.scrollTo({{top:0,behavior:'smooth'}})">Cookies Choices</button>
    </div>
  </div>
</footer>
{f'<script defer src="https://s.skimresources.com/js/{html.escape(SKIMLINKS_PUBLISHER_ID)}.skimlinks.js"></script>' if SKIMLINKS_PUBLISHER_ID else ''}
<script>
(function () {{
  var menuBtn = document.getElementById("coda-menu-btn");
  var menuDrawer = document.getElementById("coda-mobile-drawer");
  var searchBtn = document.getElementById("coda-search-btn");
  var searchDrawer = document.getElementById("coda-search-drawer");
  var searchInput = document.getElementById("site-search-input");
  if (menuBtn && menuDrawer) {{
    menuBtn.addEventListener("click", function () {{
      var open = menuDrawer.hidden;
      menuDrawer.hidden = !open;
      menuBtn.setAttribute("aria-expanded", String(open));
      if (open && searchDrawer) {{
        searchDrawer.hidden = true;
        if (searchBtn) searchBtn.setAttribute("aria-expanded", "false");
      }}
    }});
  }}
  if (searchBtn && searchDrawer) {{
    searchBtn.addEventListener("click", function () {{
      var open = searchDrawer.hidden;
      searchDrawer.hidden = !open;
      searchBtn.setAttribute("aria-expanded", String(open));
      if (open && menuDrawer) {{
        menuDrawer.hidden = true;
        if (menuBtn) menuBtn.setAttribute("aria-expanded", "false");
      }}
      if (open && searchInput) setTimeout(function () {{ searchInput.focus(); }}, 40);
    }});
  }}
}})();
</script>
<script defer src="{_asset_url("/assets/js/search.js")}"></script>
<script defer src="{_asset_url("/assets/js/article-ux.js")}"></script>
<script defer src="{_asset_url("/assets/js/newsletter.js")}"></script>
<script defer src="{_asset_url("/assets/js/pwa.js")}"></script>"""


def _newsletter_band_html() -> str:
    return f"""<section id="newsletter" class="newsletter-band">
  <div class="container">
    <div class="newsletter-box">
      <span class="kicker">DAILY DISPATCH</span>
      <h2 class="newsletter-title">The {html.escape(BRAND_DISPLAY)} Edit</h2>
      <p class="newsletter-sub">Front-row runway notes, cult beauty launches, and the pieces our editors are wearing now.</p>
      <form class="newsletter-form" data-newsletter-form>
        <input type="email" name="email" placeholder="Enter your email address" required aria-label="Email address">
        <button type="submit">SIGN UP</button>
      </form>
      <div class="newsletter-msg" data-newsletter-msg aria-live="polite"></div>
    </div>
  </div>
</section>"""


def _render_card_html(
    it: Dict[str, Any],
    ratio_cls: str = "",
    show_excerpt: bool = True,
) -> str:
    tmeta = _topic_meta_for(_resolve_sub_category(it))
    img_html = _picture_img_html(_resolve_image_src(it), it["title"], eager=False)
    media_cls = f"ed-card-media {ratio_cls}".strip()
    excerpt_html = (
        f'<p class="ed-card-excerpt">{html.escape(it.get("excerpt", ""))}</p>'
        if show_excerpt and it.get("excerpt")
        else ""
    )
    author = html.escape(it.get("author") or f"{BRAND_DISPLAY} Editors")
    return f"""<article class="ed-card">
  <a class="{media_cls}" href="{it['rel_url']}">{img_html}</a>
  <a class="kicker" href="{tmeta['path']}">{html.escape(tmeta['label'])}</a>
  <h3 class="ed-card-title"><a href="{it['rel_url']}">{html.escape(it['title'])}</a></h3>
  {excerpt_html}
  <div class="byline-meta">BY {author}</div>
</article>"""


def _load_products() -> List[Dict[str, Any]]:
    if not PRODUCTS_JSON.exists():
        return []
    try:
        products = json.loads(PRODUCTS_JSON.read_text(encoding="utf-8"))
        return products if isinstance(products, list) else []
    except Exception:
        return []


def _pick_products_for_category(
    sub_cat: str, limit: int = 2, context_text: str = ""
) -> List[Dict[str, Any]]:
    products = _load_products()
    if not products:
        return []
    sc = (sub_cat or "fashion").strip().lower()
    ctx = re.sub(r"<[^>]+>", " ", context_text or "").lower()

    scored: List[tuple[int, int, Dict[str, Any]]] = []
    for idx, p in enumerate(products):
        cats = [str(c).strip().lower() for c in (p.get("categories") or [])]
        kws = [str(k).strip().lower() for k in (p.get("keywords") or []) if str(k).strip()]
        kw_hits = sum(1 for kw in kws if kw in ctx) if ctx else 0
        score = (kw_hits * 3) + (2 if sc in cats else 0) + (2 if p.get("featured") and sc in cats else 0)
        scored.append((score, -idx, p))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [item[2] for item in scored[:limit]]


def _render_in_article_shop_html(sub_cat: str, context_text: str = "") -> str:
    picks = _pick_products_for_category(sub_cat, limit=2, context_text=context_text)
    if not picks:
        return ""
    rows: List[str] = []
    for idx, p in enumerate(picks, start=1):
        pid = html.escape(str(p.get("id") or f"shop-{sub_cat}-{idx}"))
        brand = html.escape(str(p.get("brand") or BRAND_DISPLAY))
        title = html.escape(str(p.get("title") or ""))
        price = html.escape(str(p.get("price") or ""))
        retailer = html.escape(str(p.get("retailer") or "Official Store"))
        note = html.escape(str(p.get("editor_note") or ""))
        img = html.escape(str(p.get("image") or ""))
        url = html.escape(str(p.get("url") or STORE_URL))
        if not title or not img:
            continue
        note_html = f'<p class="article-shop-note">{note}</p>' if note else ""
        rows.append(
            f"""<article class="article-shop-item">
  <a class="article-shop-thumb" href="{url}" target="_blank" rel="noopener sponsored" data-promo-id="{pid}" data-promo-title="{title}" data-promo-placement="in_article_shop">
    <img src="{img}" alt="{title}" loading="lazy" decoding="async">
  </a>
  <div>
    <div class="article-shop-brand">{brand}</div>
    <h3 class="article-shop-title"><a href="{url}" target="_blank" rel="noopener sponsored" data-promo-id="{pid}" data-promo-title="{title}" data-promo-placement="in_article_shop">{title}</a></h3>
    {note_html}
    <div class="article-shop-foot">
      <span class="article-shop-price">{price}</span>
      <span class="article-shop-retailer">AT {retailer}</span>
      <a class="btn-article-shop" href="{url}" target="_blank" rel="noopener sponsored" data-promo-id="{pid}" data-promo-title="{title}" data-promo-placement="in_article_shop">SHOP NOW</a>
    </div>
  </div>
</article>"""
        )
    if not rows:
        return ""
    return f"""<section class="article-shop-edit" aria-label="Shop The Edit">
  <div class="article-shop-heading">
    <h2>SHOP THE EDIT</h2>
    <span>CURATED BY {html.escape(BRAND_DISPLAY)}</span>
  </div>
  {"".join(rows)}
</section>"""


def _render_shop_band_html() -> str:
    products = _load_products()
    if not products:
        return ""

    featured = [p for p in products if p.get("featured")][:2]
    rest = [p for p in products if p not in featured][: max(0, 4 - len(featured))]
    display_products = (rest + featured)[:4]

    cards = []
    for idx, p in enumerate(display_products, start=1):
        pid = html.escape(str(p.get("id") or f"home-shop-{idx}"))
        brand = html.escape(str(p.get("brand") or BRAND_DISPLAY))
        title = html.escape(str(p.get("title") or ""))
        price = html.escape(str(p.get("price") or ""))
        img = html.escape(str(p.get("image") or ""))
        url = html.escape(str(p.get("url") or STORE_URL))
        if not title or not img:
            continue
        cards.append(
            f"""<article class="shop-card">
  <a class="shop-card-media" href="{url}" target="_blank" rel="noopener sponsored" data-promo-id="{pid}" data-promo-title="{title}" data-promo-placement="home_shop_band">
    <img src="{img}" alt="{title}" loading="lazy" decoding="async">
  </a>
  <div class="shop-brand">{brand}</div>
  <h3 class="shop-title"><a href="{url}" target="_blank" rel="noopener sponsored" data-promo-id="{pid}" data-promo-title="{title}" data-promo-placement="home_shop_band">{title}</a></h3>
  <div class="shop-price">{price}</div>
  <a class="btn-shop-now" href="{url}" target="_blank" rel="noopener sponsored" data-promo-id="{pid}" data-promo-title="{title}" data-promo-placement="home_shop_band">SHOP NOW</a>
</article>"""
        )

    if not cards:
        return ""

    return f"""<section class="shop-band">
  <div class="container">
    <div class="sec-head">
      <h2 class="sec-title">SHOP THE EDIT</h2>
      <a class="sec-more" href="/shopping.html">VIEW ALL &rarr;</a>
    </div>
    <div class="grid-4">
      {"".join(cards)}
    </div>
  </div>
</section>"""


def _render_feature_pair_card(it: Dict[str, Any]) -> str:
    tmeta = _topic_meta_for(_resolve_sub_category(it))
    img_html = _picture_img_html(_resolve_image_src(it), it["title"], eager=False)
    author = html.escape(it.get("author") or f"{BRAND_DISPLAY} Editors")
    return f"""<article class="feature-pair-card">
  <a class="feature-pair-media" href="{it['rel_url']}">{img_html}</a>
  <div class="feature-pair-body">
    <a class="kicker" href="{tmeta['path']}">{html.escape(tmeta['label'])}</a>
    <h3 class="feature-pair-title"><a href="{it['rel_url']}">{html.escape(it['title'])}</a></h3>
    <p class="feature-pair-deck">{html.escape(it.get('excerpt', ''))}</p>
    <div class="byline-meta">BY {author}</div>
  </div>
</article>"""


def _centered_sec_head(title: str, href: str, link_label: str) -> str:
    return f"""<div class="sec-head-centered">
  <div class="sec-head-line-row">
    <h2 class="sec-title">{title}</h2>
  </div>
  <a class="sec-more" href="{href}">{link_label} &rarr;</a>
</div>"""


def _render_homepage(published: List[Dict[str, Any]]) -> str:
    if not published:
        hero_html = """<section class="hero-section">
  <div class="container">
    <h1 class="hero-lead-title">PICKSTYLEGO Fashion &amp; Culture Dispatch</h1>
    <p class="hero-lead-deck">Editorial features are being prepared. Check back shortly.</p>
  </div>
</section>"""
        preload = ""
        body_sections = ""
    else:
        lead = published[0]
        lead_meta = _topic_meta_for(_resolve_sub_category(lead))
        lead_img_src = _resolve_image_src(lead)
        preload = _hero_preload_html(lead_img_src)
        lead_img_html = _picture_img_html(lead_img_src, lead["title"], eager=True)
        lead_author = html.escape(lead.get("author") or f"{BRAND_DISPLAY} Editors")

        trending_items = published[1:5] or published[:4]
        trending_cards = []
        for i, item in enumerate(trending_items, start=1):
            imeta = _topic_meta_for(_resolve_sub_category(item))
            thumb_html = _picture_img_html(_resolve_image_src(item), item["title"], eager=False)
            trending_cards.append(
                f"""<article class="trending-card">
  <a class="trending-thumb" href="{item['rel_url']}">{thumb_html}</a>
  <div>
    <div class="trending-num">{i:02d} &middot; {html.escape(imeta['label'])}</div>
    <h3 class="trending-title"><a href="{item['rel_url']}">{html.escape(item['title'])}</a></h3>
  </div>
</article>"""
            )

        hero_html = f"""<section class="cover-hero-wrap">
  <article class="cover-hero">
    <a class="cover-hero-media" href="{lead['rel_url']}">{lead_img_html}</a>
    <div class="cover-hero-scrim" aria-hidden="true"></div>
    <div class="cover-hero-overlay">
      <a class="kicker" href="{lead_meta['path']}">{html.escape(lead_meta['label'])} &middot; COVER STORY</a>
      <h1 class="cover-hero-title"><a href="{lead['rel_url']}">{html.escape(lead['title'])}</a></h1>
      <p class="cover-hero-deck">{html.escape(lead.get('excerpt', ''))}</p>
      <div class="byline-meta">BY {lead_author} &middot; {lead.get('date_display', '')}</div>
    </div>
  </article>
</section>
<section class="trending-strip" aria-label="Trending Now">
  <div class="container">
    <h2 class="trending-strip-label">TRENDING NOW</h2>
    <div class="trending-grid">
      {"".join(trending_cards)}
    </div>
  </div>
</section>"""

        def _pick_for(slugs: set[str], count: int, exclude_ids: set[str]) -> List[Dict[str, Any]]:
            primary = [a for a in published if _resolve_sub_category(a) in slugs and a["id"] not in exclude_ids]
            if len(primary) < count:
                fallback = [a for a in published if a not in primary and a["id"] not in exclude_ids]
                primary.extend(fallback[: count - len(primary)])
            return primary[:count]

        used_ids: set[str] = {a["id"] for a in published[:5]}

        fashion_items = _pick_for({"fashion", "style"}, 6, used_ids)
        fashion_pair = "".join(_render_feature_pair_card(it) for it in fashion_items[:2])
        fashion_row = "".join(_render_card_html(it, ratio_cls="", show_excerpt=False) for it in fashion_items[2:6])

        runway_items = _pick_for({"runway"}, 4, set())
        runway_lead = runway_items[0]
        runway_sub = runway_items[1:4]
        runway_lead_img = _picture_img_html(_resolve_image_src(runway_lead), runway_lead["title"], eager=False)
        runway_sub_cards = "".join(_render_card_html(it, ratio_cls="ratio-4x5", show_excerpt=False) for it in runway_sub)

        celeb_items = _pick_for({"celebrity"}, 4, set())
        celeb_cards = "".join(_render_card_html(it, ratio_cls="ratio-4x5", show_excerpt=False) for it in celeb_items)

        beauty_items = _pick_for({"beauty"}, 5, set())
        beauty_pair = "".join(_render_feature_pair_card(it) for it in beauty_items[:2])
        beauty_row = "".join(_render_card_html(it, ratio_cls="ratio-4x5", show_excerpt=False) for it in beauty_items[2:5])

        culture_items = _pick_for({"culture", "style", "shopping"}, 4, set())
        culture_cards = "".join(_render_card_html(it, ratio_cls="ratio-4x5", show_excerpt=False) for it in culture_items)

        body_sections = f"""<section class="editorial-section">
  <div class="container">
    {_centered_sec_head("FASHION", "/fashion.html", "EXPLORE ALL FASHION")}
    <div class="feature-pair">
      {fashion_pair}
    </div>
    <div class="grid-4">
      {fashion_row}
    </div>
  </div>
</section>

<section class="editorial-section">
  <div class="container">
    {_centered_sec_head("CELEBRITY STYLE", "/celebrity.html", "EXPLORE CELEBRITY STYLE")}
    <div class="grid-4">
      {celeb_cards}
    </div>
  </div>
</section>

<section class="band-dark">
  <div class="container">
    <div class="sec-head">
      <h2 class="sec-title">RUNWAY &amp; COLLECTIONS</h2>
      <a class="sec-more" href="/runway.html">ALL SHOWS &rarr;</a>
    </div>
    <div class="runway-hero-grid">
      <a class="runway-hero-media" href="{runway_lead['rel_url']}">{runway_lead_img}</a>
      <div>
        <span class="kicker">FRONT ROW REPORT</span>
        <h3 class="runway-hero-title"><a href="{runway_lead['rel_url']}">{html.escape(runway_lead['title'])}</a></h3>
        <p class="runway-hero-deck">{html.escape(runway_lead.get('excerpt', ''))}</p>
        <a class="btn-outline-light" href="{runway_lead['rel_url']}">READ THE REVIEW</a>
      </div>
    </div>
    <div class="grid-3">
      {runway_sub_cards}
    </div>
  </div>
</section>

<section class="editorial-section">
  <div class="container">
    {_centered_sec_head("BEAUTY", "/beauty.html", "EXPLORE ALL BEAUTY")}
    <div class="feature-pair">
      {beauty_pair}
    </div>
    <div class="grid-3">
      {beauty_row}
    </div>
  </div>
</section>

{_render_shop_band_html()}

<section class="editorial-section">
  <div class="container">
    {_centered_sec_head("CULTURE &amp; STYLE", "/culture.html", "EXPLORE CULTURE")}
    <div class="grid-4">
      {culture_cards}
    </div>
  </div>
</section>"""

    page_title = f"{BRAND_DISPLAY} — Fashion, Beauty, Runway & Culture Magazine"
    page_desc = (
        f"{BRAND_DISPLAY} covers the latest runway collections, street style, beauty intelligence, "
        "and cultural dispatches."
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(page_title)}</title>
  <meta name="description" content="{html.escape(page_desc)}">
  <link rel="canonical" href="{SITE_URL}/">
  <link rel="alternate" type="application/rss+xml" title="{html.escape(BRAND_DISPLAY)} RSS" href="/feed.xml">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{html.escape(page_title)}">
  <meta property="og:description" content="{html.escape(page_desc)}">
  <meta property="og:url" content="{SITE_URL}/">
  <meta property="og:site_name" content="{html.escape(BRAND_DISPLAY)}">
{preload}{GOOGLE_FONTS_HTML}
{PWA_HEAD_HTML}
  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
</head>
<body>
<a class="skip-link" href="#main-content">Skip to content</a>
{_header_html(active_slug="")}
<main id="main-content">
  {hero_html}
  {body_sections}
  {_newsletter_band_html()}
</main>
{_footer_html()}
</body>
</html>"""


def _render_listing_page(
    tmeta: Dict[str, str],
    items: List[Dict[str, Any]],
) -> str:
    slug = tmeta["slug"]
    title = tmeta["title"]
    subtitle = tmeta["subtitle"]
    canonical = f"{SITE_URL}{tmeta['path']}"

    if not items:
        body = '<p class="ed-card-excerpt" style="text-align:center;">No stories published in this section yet.</p>'
    else:
        lead = items[0]
        lead_img = _picture_img_html(_resolve_image_src(lead), lead["title"], eager=True)
        lead_author = html.escape(lead.get("author") or f"{BRAND_DISPLAY} Editors")
        rest = items[1:]
        cards_html = "".join(_render_card_html(it, ratio_cls="", show_excerpt=True) for it in rest)
        grid_block = (
            f'<div class="grid-3">{cards_html}</div>'
            if cards_html
            else ""
        )
        body = f"""<div class="cat-lead-wrap">
  <div class="grid-2" style="align-items:center;">
    <a class="hero-lead-media" href="{lead['rel_url']}">{lead_img}</a>
    <div>
      <span class="kicker">{html.escape(tmeta['label'])} &middot; LEAD STORY</span>
      <h2 class="hero-lead-title" style="font-size:clamp(1.8rem,3vw,2.6rem);"><a href="{lead['rel_url']}">{html.escape(lead['title'])}</a></h2>
      <p class="hero-lead-deck">{html.escape(lead.get('excerpt', ''))}</p>
      <div class="byline-meta">BY {lead_author} &middot; {lead.get('date_display', '')}</div>
    </div>
  </div>
</div>
{grid_block}"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)} — {html.escape(BRAND_DISPLAY)}</title>
  <meta name="description" content="{html.escape(subtitle)}">
  <link rel="canonical" href="{canonical}">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{html.escape(title)} — {html.escape(BRAND_DISPLAY)}">
  <meta property="og:description" content="{html.escape(subtitle)}">
  <meta property="og:url" content="{canonical}">
{GOOGLE_FONTS_HTML}
{PWA_HEAD_HTML}
  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
</head>
<body>
<a class="skip-link" href="#main-content">Skip to content</a>
{_header_html(active_slug=slug)}
<main id="main-content">
  <section class="cat-header">
    <div class="container">
      <span class="kicker">{html.escape(BRAND_DISPLAY)} SECTION</span>
      <h1 class="cat-title">{html.escape(title)}</h1>
      <p class="cat-subtitle">{html.escape(subtitle)}</p>
    </div>
  </section>
  <div class="container" style="padding-bottom:48px;">
    {body}
  </div>
  {_newsletter_band_html()}
</main>
{_footer_html()}
</body>
</html>"""


AUTHOR_BIOS: Dict[str, Dict[str, str]] = {
    "Claire Vance": {
        "role": "Senior Fashion & Street Style Editor",
        "bio": "Claire Vance covers New York and Paris street style, architectural tailoring, and the evolving uniform of modern luxury wardrobes.",
    },
    "Nadia Kim": {
        "role": "Beauty & Skincare Director",
        "bio": "Nadia Kim reports on backstage runway artistry, clinical skincare formulation, and modern fragrance houses for PickStyleGo.",
    },
    "Sophia Chen": {
        "role": "Runway & Collections Critic",
        "bio": "Sophia Chen tracks international fashion weeks across Paris, Milan, London, and New York with an eye for atelier craft and silhouette.",
    },
    "Julian Mercer": {
        "role": "Culture & Arts Editor",
        "bio": "Julian Mercer writes on costume exhibitions, cinema styling, contemporary art spaces, and the intersection of design and culture.",
    },
    "Ava Sterling": {
        "role": "Market & Shopping Editor",
        "bio": "Ava Sterling curates investment leather goods, tailoring staples, and vetted seasonal pieces for Shop The Edit.",
    },
    "Camille Diorio": {
        "role": "Style & Wardrobe Architect",
        "bio": "Camille Diorio specializes in tonal dressing, capsule wardrobes, and high-low styling essays for everyday wear.",
    },
}


def _author_bio_html(author_name: str) -> str:
    name_clean = (author_name or f"{BRAND_DISPLAY} Editors").strip()
    meta = AUTHOR_BIOS.get(
        name_clean,
        {
            "role": f"{BRAND_DISPLAY} Editorial Desk",
            "bio": f"Reporting on luxury fashion, runway collections, beauty intelligence, and modern culture for {BRAND_DISPLAY}.",
        },
    )
    parts = [p[0].upper() for p in name_clean.split()[:2] if p]
    initials = "".join(parts) or "PS"
    return f"""<aside class="author-bio-box" aria-label="About the author">
  <div class="author-monogram" aria-hidden="true">{html.escape(initials)}</div>
  <div>
    <div class="author-bio-name">{html.escape(name_clean)} <span class="author-bio-role">&middot; {html.escape(meta['role'])}</span></div>
    <p class="author-bio-text">{html.escape(meta['bio'])}</p>
  </div>
</aside>"""


SEO_CLUSTERS: Dict[str, Dict[str, Any]] = {
    "bags-accessories": {
        "label": "Handbags & Leather Accessories",
        "keywords": [
            "handbag", "tote", "bag", "dior", "misela", "atorie", "crossbody",
            "michael kors", "belt", "madewell", "leather", "accessories",
            "hardware", "samba", "sneaker", "shoes", "footwear",
        ],
    },
    "skincare-led-beauty": {
        "label": "Clinical Skincare & LED Beauty",
        "keywords": [
            "skincare", "serum", "peptide", "copper", "niod", "led",
            "red light", "currentbody", "mask", "barrier", "glass-skin",
            "hydration", "lip mask", "laneige", "body care", "sol de janeiro",
        ],
    },
    "makeup-fragrance": {
        "label": "Makeup, Fragrance & Gift Edits",
        "keywords": [
            "perfume", "fragrance", "parfum", "max mara", "scent", "blush",
            "rhode", "makeup", "vieve", "lip", "glow", "complexion",
            "gift set", "beauty", "cracker",
        ],
    },
    "athleisure-loungewear": {
        "label": "Off-Duty Athleisure & Loungewear",
        "keywords": [
            "vuori", "lululemon", "align", "jogger", "leggings", "athleisure",
            "loungewear", "pajama", "flannel", "sleepwear", "off-duty",
            "travel", "knit",
        ],
    },
    "quiet-luxury-wardrobe": {
        "label": "Quiet Luxury, Tailoring & Runway",
        "keywords": [
            "quiet luxury", "tailoring", "trench", "wool coat", "cashmere",
            "blazer", "capsule", "wardrobe", "linen", "silk", "monochrome",
            "runway", "couture", "paris", "street style", "atelier", "collection",
        ],
    },
    "celebrity-style": {
        "label": "Celebrity Style & Red Carpet",
        "keywords": [
            "celebrity", "red carpet", "met gala", "oscars", "cannes", "premiere",
            "angelina jolie", "zendaya", "hailey bieber", "bella hadid", "rihanna",
            "taylor swift", "elle fanning", "princess of wales", "bianca censori",
            "camille rowe", "spotted wearing", "front row",
        ],
    },
}


def _article_search_blob(article: Dict[str, Any]) -> str:
    return " ".join(
        str(article.get(k, "") or "")
        for k in ("title", "excerpt", "target_keyword", "category", "sub_category")
    ).lower()


def _resolve_article_cluster(article: Dict[str, Any]) -> str:
    explicit = str(article.get("cluster", "")).strip().lower()
    if explicit in SEO_CLUSTERS:
        return explicit
    blob = _article_search_blob(article)
    best_cluster = ""
    best_hits = 0
    for key, meta in SEO_CLUSTERS.items():
        hits = 0
        for kw in meta["keywords"]:
            if re.search(rf"\b{re.escape(kw)}\b", blob):
                hits += 1
        if hits > best_hits:
            best_hits = hits
            best_cluster = key
    if best_cluster:
        return best_cluster
    sub_cat = _resolve_sub_category(article)
    if sub_cat == "celebrity":
        return "celebrity-style"
    if sub_cat == "beauty":
        return "skincare-led-beauty"
    if sub_cat == "shopping":
        return "bags-accessories"
    if sub_cat == "style":
        return "athleisure-loungewear"
    return "quiet-luxury-wardrobe"


def _is_flagship_guide(article: Dict[str, Any]) -> bool:
    aid = str(article.get("id", "")).strip().lower()
    return (
        aid.startswith(("shopmy-", "evergreen-"))
        or bool(article.get("is_evergreen"))
        or bool(article.get("buying_intent"))
        or bool(article.get("is_pillar"))
    )


def _pick_cluster_links(
    item: Dict[str, Any],
    all_published: List[Dict[str, Any]],
    limit: int = 4,
) -> Tuple[str, List[Dict[str, Any]]]:
    cluster_key = _resolve_article_cluster(item)
    item_id = item["id"]
    item_blob = _article_search_blob(item)
    cluster_kws = SEO_CLUSTERS[cluster_key]["keywords"]
    item_hits = {kw for kw in cluster_kws if re.search(rf"\b{re.escape(kw)}\b", item_blob)}

    same_scored: List[Tuple[int, float, Dict[str, Any]]] = []
    fallback_flagships: List[Tuple[int, float, Dict[str, Any]]] = []

    for cand in all_published:
        if cand["id"] == item_id:
            continue
        cand_ts = _parse_dt(str(cand.get("published_at", ""))).timestamp()
        cand_id_low = str(cand.get("id", "")).strip().lower()
        is_shopmy = cand_id_low.startswith("shopmy-")
        is_flagship = _is_flagship_guide(cand)

        if _resolve_article_cluster(cand) == cluster_key:
            score = (25 if is_shopmy else 0) + (18 if is_flagship else 0)
            cand_blob = _article_search_blob(cand)
            shared = sum(1 for kw in item_hits if re.search(rf"\b{re.escape(kw)}\b", cand_blob))
            score += shared * 2
            same_scored.append((score, cand_ts, cand))
        elif is_flagship:
            fscore = (25 if is_shopmy else 0) + 18
            fallback_flagships.append((fscore, cand_ts, cand))

    same_scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    chosen: List[Dict[str, Any]] = [x[2] for x in same_scored[:limit]]
    seen_ids = {c["id"] for c in chosen}

    if len(chosen) < min(3, limit):
        fallback_flagships.sort(key=lambda x: (x[0], x[1]), reverse=True)
        for _, _, fc in fallback_flagships:
            if len(chosen) >= limit:
                break
            if fc["id"] not in seen_ids:
                chosen.append(fc)
                seen_ids.add(fc["id"])

    return cluster_key, chosen


def _render_cluster_links_html(cluster_key: str, cluster_links: List[Dict[str, Any]]) -> str:
    if not cluster_links:
        return ""
    cluster_label = SEO_CLUSTERS.get(cluster_key, {}).get("label", "Editorial Edit")
    items_html = []
    for rel in cluster_links:
        if _is_flagship_guide(rel):
            badge_cls = "seo-cluster-badge seo-cluster-badge--guide"
            badge_txt = "BUYING GUIDE"
        else:
            badge_cls = "seo-cluster-badge"
            badge_txt = _topic_meta_for(_resolve_sub_category(rel))["label"].upper()
        items_html.append(
            '<li class="seo-cluster-item">'
            f'<span class="{badge_cls}">{html.escape(badge_txt)}</span>'
            f'<a class="seo-cluster-link" href="{rel["rel_url"]}">{html.escape(rel["title"])}</a>'
            '</li>'
        )
    return (
        '<nav class="seo-cluster-box" aria-label="In This Guide Series">'
        f'<div class="seo-cluster-kicker">TOPIC CLUSTER &middot; {html.escape(cluster_label.upper())}</div>'
        '<h2 class="seo-cluster-heading">ESSENTIAL READING IN THIS EDIT</h2>'
        f'<ul class="seo-cluster-list">{"".join(items_html)}</ul>'
        '</nav>'
    )


def _seo_title_tag(raw_title: str) -> str:
    t = str(raw_title or "").strip()
    full = f"{t} — {BRAND_DISPLAY}"
    if len(full) <= 65:
        return full
    if len(t) <= 65:
        return t
    cut = t[:62].rsplit(" ", 1)[0].rstrip(" :,-—–|;")
    return f"{cut}..." if cut else t[:62] + "..."


def _render_takeaways_html(item: Dict[str, Any]) -> str:
    raw = item.get("takeaways") or []
    points = [str(x).strip() for x in raw if str(x).strip()][:4]
    if not points:
        return ""
    lis = "".join(f"<li>{html.escape(pt)}</li>" for pt in points)
    return (
        '<aside class="article-takeaways" aria-label="Key Takeaways">'
        '<div class="article-takeaways-kicker">IN THIS EDIT</div>'
        '<h2 class="article-takeaways-heading">KEY TAKEAWAYS</h2>'
        f'<ul class="article-takeaways-list">{lis}</ul>'
        '</aside>'
    )


def _inject_in_article_figures_html(
    item: Dict[str, Any],
    body_html: str,
    tmeta: Dict[str, str],
    all_published: List[Dict[str, Any]],
    exclude_ids: set[str] | None = None,
) -> str:
    if not body_html or "<figure" in body_html.lower():
        return body_html
    h2s = list(re.finditer(r"<h2\b[^>]*>", body_html, flags=re.IGNORECASE))
    if len(h2s) < 2:
        return body_html

    hero_src = _resolve_image_src(item)
    excl = set(exclude_ids or set())
    excl.add(str(item.get("id") or ""))
    figures: List[str] = []

    # Candidate 1: Contextual ShopMy / partner product figure
    picks = _pick_products_for_category(
        tmeta["slug"],
        limit=2,
        context_text=f"{item.get('title', '')} {item.get('excerpt', '')} {body_html}",
    )
    if picks:
        p = picks[0]
        p_img = str(p.get("image") or "").strip()
        p_title = str(p.get("title") or "").strip()
        p_brand = str(p.get("brand") or BRAND_DISPLAY).strip()
        p_url = str(p.get("url") or STORE_URL).strip()
        p_id = str(p.get("id") or "inline-product").strip()
        if p_img.startswith("https://") and p_title and p_img != hero_src:
            alt_text = f"{p_brand} {p_title} — {item.get('title', '')}"
            figures.append(
                '<figure class="in-article-figure in-article-figure--product">'
                '<div class="in-article-figure-media">'
                f'<img src="{html.escape(p_img)}" alt="{html.escape(alt_text)}" loading="lazy" decoding="async">'
                '</div>'
                '<figcaption class="in-article-figure-caption">'
                f'<strong>{html.escape(p_brand)}</strong> &mdash; {html.escape(p_title)} &middot; '
                f'<a href="{html.escape(p_url)}" target="_blank" rel="noopener sponsored" '
                f'data-promo-id="{html.escape(p_id)}" data-promo-title="{html.escape(p_title)}" '
                'data-promo-placement="in_article_figure">Shop Now &rarr;</a>'
                '</figcaption>'
                '</figure>'
            )

    # Candidate 2: Cohesive cluster editorial photograph
    cluster_key = _resolve_article_cluster(item)
    cand_pool = [
        a for a in all_published
        if str(a.get("id") or "") not in excl
        and _resolve_article_cluster(a) == cluster_key
        and _resolve_image_src(a)
        and _resolve_image_src(a) != hero_src
    ]
    if not cand_pool:
        cand_pool = [
            a for a in all_published
            if str(a.get("id") or "") not in excl
            and _resolve_sub_category(a) == tmeta["slug"]
            and _resolve_image_src(a)
            and _resolve_image_src(a) != hero_src
        ]
    if cand_pool:
        cand = cand_pool[0]
        c_img = _resolve_image_src(cand)
        c_title = str(cand.get("title") or "").strip()
        c_url = str(cand.get("rel_url") or "")
        alt_text = f"{c_title} — {BRAND_DISPLAY} Editorial"
        figures.append(
            '<figure class="in-article-figure">'
            f'<div class="in-article-figure-media">{_picture_img_html(c_img, alt_text, eager=False)}</div>'
            '<figcaption class="in-article-figure-caption">'
            f'{html.escape(c_title)} &middot; <a href="{c_url}">Read the edit &rarr;</a>'
            '</figcaption>'
            '</figure>'
        )

    if not figures:
        return body_html

    insertions: List[Tuple[int, str]] = []
    insertions.append((h2s[1].start(), figures[0]))
    if len(h2s) >= 3 and len(figures) >= 2:
        insertions.append((h2s[2].start(), figures[1]))

    out = body_html
    for pos, fig_html in sorted(insertions, key=lambda x: x[0], reverse=True):
        out = out[:pos] + fig_html + out[pos:]
    return out


def _inject_related_story_html(body_html: str, rel: Dict[str, Any] | None) -> str:
    if not body_html or not rel:
        return body_html
    img_src = _resolve_image_src(rel)
    thumb_html = _picture_img_html(img_src, rel["title"], eager=False) if img_src else ""
    card = (
        '<aside class="in-article-related" aria-label="Related Story">'
        f'<a class="in-article-related-thumb" href="{rel["rel_url"]}">{thumb_html}</a>'
        '<div>'
        '<span class="in-article-related-kicker">RELATED STORY</span>'
        f'<h3 class="in-article-related-title"><a href="{rel["rel_url"]}">{html.escape(rel["title"])}</a></h3>'
        '</div>'
        '</aside>'
    )
    matches = list(re.finditer(r"</p>", body_html, flags=re.IGNORECASE))
    if len(matches) >= 2:
        pos = matches[1].end()
        return body_html[:pos] + card + body_html[pos:]
    if matches:
        pos = matches[0].end()
        return body_html[:pos] + card + body_html[pos:]
    return body_html + card


def _render_article_page(item: Dict[str, Any], all_published: List[Dict[str, Any]]) -> str:
    tmeta = _topic_meta_for(_resolve_sub_category(item))
    canonical = item["canonical_url"]
    img_src = _resolve_image_src(item)
    abs_img = _absolute_image_url(item)
    preload = _hero_preload_html(img_src)
    hero_img_html = _picture_img_html(img_src, item["title"], eager=True)
    raw_author = str(item.get("author") or f"{BRAND_DISPLAY} Editors").strip()
    author = html.escape(raw_author)
    read_mins = _reading_time_minutes(item.get("body_html", ""))
    pub_iso = item.get("published_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    cluster_key, cluster_links = _pick_cluster_links(item, all_published, limit=4)
    related = [a for a in all_published if a["id"] != item["id"] and _resolve_sub_category(a) == tmeta["slug"]]
    if len(related) < 4:
        related.extend([a for a in all_published if a["id"] != item["id"] and a not in related])
    in_body_rel = cluster_links[0] if cluster_links else (related[0] if related else None)
    bottom_pool = [a for a in related if not in_body_rel or a["id"] != in_body_rel["id"]]
    bottom_related = bottom_pool[:3] if bottom_pool else related[:3]
    related_cards = "".join(_render_card_html(r, ratio_cls="", show_excerpt=False) for r in bottom_related)

    enriched_body = _inject_related_story_html(item.get("body_html", ""), in_body_rel)
    excl_fig_ids = {in_body_rel["id"]} if in_body_rel else set()
    enriched_body = _inject_in_article_figures_html(
        item, enriched_body, tmeta, all_published, exclude_ids=excl_fig_ids
    )
    takeaways_html = _render_takeaways_html(item)
    cluster_box_html = _render_cluster_links_html(cluster_key, cluster_links)
    seo_title = _seo_title_tag(item["title"])

    faqs_list = [
        f for f in (item.get("faqs") or [])
        if isinstance(f, dict) and str(f.get("question", "")).strip() and str(f.get("answer", "")).strip()
    ]
    faq_html = ""
    faq_ld_tag = ""
    if faqs_list:
        faq_items_html = "".join(
            f'<div class="article-faq-item"><h3 class="article-faq-q">{html.escape(str(f["question"]))}</h3>'
            f'<p class="article-faq-a">{html.escape(str(f["answer"]))}</p></div>'
            for f in faqs_list[:5]
        )
        faq_html = f'<section class="article-faq" aria-label="Frequently Asked Questions"><h2 class="article-faq-heading">FREQUENTLY ASKED QUESTIONS</h2>{faq_items_html}</section>'
        ld_faq = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": str(f["question"]),
                    "acceptedAnswer": {"@type": "Answer", "text": str(f["answer"])},
                }
                for f in faqs_list[:5]
            ],
        }
        faq_ld_tag = f'\n  <script type="application/ld+json">{json.dumps(ld_faq, ensure_ascii=False)}</script>'

    ld_news = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": item["title"],
        "description": item.get("excerpt", ""),
        "image": [abs_img],
        "datePublished": pub_iso,
        "dateModified": pub_iso,
        "author": {"@type": "Person", "name": raw_author},
        "publisher": {
            "@type": "Organization",
            "name": BRAND_DISPLAY,
            "url": SITE_URL,
        },
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
    }
    ld_crumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": BRAND_DISPLAY, "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": tmeta["label"], "item": f"{SITE_URL}{tmeta['path']}"},
            {"@type": "ListItem", "position": 3, "name": item["title"], "item": canonical},
        ],
    }

    u_enc = quote_plus(canonical)
    t_enc = quote_plus(item["title"])
    media_credit_raw = str(item.get("media_credit_html") or "").strip()
    caption_html = media_credit_raw if media_credit_raw else html.escape(item.get("image_credit") or f"{BRAND_DISPLAY} Editorial")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(seo_title)}</title>
  <meta name="description" content="{html.escape(item.get('excerpt', ''))}">
  <link rel="canonical" href="{canonical}">
  <meta property="og:type" content="article">
  <meta property="og:title" content="{html.escape(item['title'])}">
  <meta property="og:description" content="{html.escape(item.get('excerpt', ''))}">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="{html.escape(abs_img)}">
  <meta property="og:site_name" content="{html.escape(BRAND_DISPLAY)}">
  <meta property="article:published_time" content="{html.escape(pub_iso)}">
  <meta property="article:author" content="{author}">
  <meta property="article:section" content="{html.escape(tmeta['label'])}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(item['title'])}">
  <meta name="twitter:description" content="{html.escape(item.get('excerpt', ''))}">
  <meta name="twitter:image" content="{html.escape(abs_img)}">
{preload}{GOOGLE_FONTS_HTML}
{PWA_HEAD_HTML}
  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
  <script type="application/ld+json">{json.dumps(ld_news, ensure_ascii=False)}</script>
  <script type="application/ld+json">{json.dumps(ld_crumb, ensure_ascii=False)}</script>{faq_ld_tag}
</head>
<body>
<div class="reading-progress-wrap" aria-hidden="true"><div id="reading-progress-bar" class="reading-progress-bar"></div></div>
<a class="skip-link" href="#main-content">Skip to content</a>
{_header_html(active_slug=tmeta['slug'])}
<main id="main-content" class="article-main">
  <div class="container">
    <header class="article-header">
      <a class="kicker" href="{tmeta['path']}">{html.escape(tmeta['label'])}</a>
      <h1 class="article-title">{html.escape(item['title'])}</h1>
      <p class="article-deck">{html.escape(item.get('excerpt', ''))}</p>
      <div class="article-meta-bar">
        <span>BY {author}</span>
        <span>&middot;</span>
        <span>{html.escape(item.get('date_display', ''))}</span>
        <span>&middot;</span>
        <span>{read_mins} MIN READ</span>
        <div class="share-row">
          <a class="share-btn" data-share-network="x" href="https://twitter.com/intent/tweet?url={u_enc}&text={t_enc}" target="_blank" rel="noopener">X</a>
          <a class="share-btn" data-share-network="pinterest" href="https://pinterest.com/pin/create/button/?url={u_enc}&description={t_enc}" target="_blank" rel="noopener">PIN</a>
          <button class="share-btn share-copy-btn" type="button" data-copy-url="{html.escape(canonical)}">COPY LINK</button>
        </div>
      </div>
    </header>

    <figure class="article-hero-wrap">
      <div class="article-hero-media">{hero_img_html}</div>
      <figcaption class="article-hero-caption">{caption_html}</figcaption>
    </figure>

    {takeaways_html}
    <div class="article-body">
      {enriched_body}
    </div>

    {cluster_box_html}
    {_render_in_article_shop_html(tmeta['slug'], f"{item.get('title', '')} {item.get('excerpt', '')} {item.get('body_html', '')}")}
    {faq_html}
    {_author_bio_html(raw_author)}

    <section class="related-section">
      <div class="sec-head">
        <h2 class="sec-title">MORE FROM {html.escape(BRAND_DISPLAY)}</h2>
        <a class="sec-more" href="{tmeta['path']}">MORE {html.escape(tmeta['label'].upper())} &rarr;</a>
      </div>
      <div class="grid-3">
        {related_cards}
      </div>
    </section>
  </div>
  {_newsletter_band_html()}
</main>
{_footer_html()}
</body>
</html>"""


def _write_sitemaps_and_rss(published: List[Dict[str, Any]]) -> None:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    urls: List[str] = [f"{SITE_URL}/"]
    urls.extend(f"{SITE_URL}{t['path']}" for t in TOPIC_PAGES)
    urls.extend(f"{SITE_URL}{p}" for p in ("/about.html", "/editorial-policy.html", "/privacy.html", "/dmca.html"))
    urls.extend(it["canonical_url"] for it in published)

    url_entries = "\n".join(
        f"  <url><loc>{xml_escape(u)}</loc><lastmod>{now_iso}</lastmod></url>" for u in urls
    )
    sitemap_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{url_entries}\n"
        "</urlset>\n"
    )
    (BASE_DIR / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    news_entries = []
    for it in published[:50]:
        pub_iso = _parse_dt(it.get("published_at", "")).strftime("%Y-%m-%dT%H:%M:%SZ")
        news_entries.append(
            f"""  <url>
    <loc>{xml_escape(it['canonical_url'])}</loc>
    <news:news>
      <news:publication><news:name>{xml_escape(BRAND_DISPLAY)}</news:name><news:language>en</news:language></news:publication>
      <news:publication_date>{pub_iso}</news:publication_date>
      <news:title>{xml_escape(it['title'])}</news:title>
    </news:news>
  </url>"""
        )
    news_sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n'
        + "\n".join(news_entries)
        + "\n</urlset>\n"
    )
    (BASE_DIR / "news-sitemap.xml").write_text(news_sitemap, encoding="utf-8")

    rss_items = []
    for it in published[:30]:
        pub_rfc = format_datetime(_parse_dt(it.get("published_at", "")))
        rss_items.append(
            f"""    <item>
      <title>{xml_escape(it['title'])}</title>
      <link>{xml_escape(it['canonical_url'])}</link>
      <guid isPermaLink="true">{xml_escape(it['canonical_url'])}</guid>
      <pubDate>{pub_rfc}</pubDate>
      <description>{xml_escape(it.get('excerpt', ''))}</description>
    </item>"""
        )
    feed_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        f"    <title>{xml_escape(BRAND_DISPLAY)} — Fashion &amp; Culture</title>\n"
        f"    <link>{xml_escape(SITE_URL + '/')}</link>\n"
        f"    <description>{xml_escape(BRAND_DISPLAY)} fashion, runway, beauty &amp; style dispatches.</description>\n"
        "    <language>en-us</language>\n"
        + "\n".join(rss_items)
        + "\n  </channel>\n</rss>\n"
    )
    (BASE_DIR / "feed.xml").write_text(feed_xml, encoding="utf-8")


def _render_static_page(slug: str, title: str, subtitle: str, body_html: str) -> str:
    canonical = f"{SITE_URL}/{slug}.html"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)} — {html.escape(BRAND_DISPLAY)}</title>
  <meta name="description" content="{html.escape(subtitle)}">
  <link rel="canonical" href="{canonical}">
{GOOGLE_FONTS_HTML}
{PWA_HEAD_HTML}
  <link rel="stylesheet" href="{_css_href()}">
{_analytics_meta()}
</head>
<body>
<a class="skip-link" href="#main-content">Skip to content</a>
{_header_html(active_slug="")}
<main id="main-content">
  <section class="cat-header">
    <div class="container">
      <span class="kicker">{html.escape(BRAND_DISPLAY)} MAGAZINE</span>
      <h1 class="cat-title">{html.escape(title)}</h1>
      <p class="cat-subtitle">{html.escape(subtitle)}</p>
    </div>
  </section>
  <div class="container" style="padding-bottom:64px;">
    <div class="article-body">
      {body_html}
    </div>
  </div>
  {_newsletter_band_html()}
</main>
{_footer_html()}
</body>
</html>"""


def _sync_static_pages() -> None:
    pages = [
        (
            "about",
            f"About {BRAND_DISPLAY}",
            "Independent fashion journalism, runway critique, beauty intelligence, and modern style.",
            f"<p>{html.escape(BRAND_DISPLAY)} (pickstylego.com) is an independent digital fashion, beauty, runway, and cultural publication dedicated to sharp editorial critique and timeless wardrobe architecture.</p>"
            "<h2>Our Editorial Scope</h2>"
            "<p>Across six dedicated desks—Fashion, Beauty, Runway, Culture, Shopping, and Style—our editors cover international fashion weeks, backstage artistry, gallery exhibitions, and vetted investment pieces.</p>"
            f"<p>For press inquiries, partnerships, or editorial correspondence, contact <a href=\"mailto:{html.escape(CONTACT_EMAIL)}\">{html.escape(CONTACT_EMAIL)}</a>.</p>",
        ),
        (
            "editorial-policy",
            "Editorial Standards",
            "Accuracy, attribution, and independent selection across every dispatch.",
            f"<p>Every article published on {html.escape(BRAND_DISPLAY)} undergoes editorial review for factual grounding, clear source attribution, and original commentary.</p>"
            "<h2>Affiliate &amp; Shopping Transparency</h2>"
            "<p>Items featured in Shop The Edit are selected independently by market editors. Purchases made through partner links may earn a modest commission at no added cost to the reader.</p>"
            "<h2>Beauty &amp; Wellness Note</h2>"
            "<p>Skincare and cosmetic coverage is informational only and does not replace advice from a board-certified dermatologist.</p>",
        ),
        (
            "privacy",
            "Privacy Policy",
            "How pickstylego.com handles analytics, cookies, and reader communications.",
            f"<p>{html.escape(BRAND_DISPLAY)} respects reader privacy. We collect minimal aggregate analytics to understand readership interest across fashion and beauty sections.</p>"
            "<h2>Cookies &amp; Analytics</h2>"
            "<p>You can disable cookies in your browser settings at any time. Newsletter subscriptions are strictly opt-in and can be unsubscribed with one click.</p>"
            f"<p>Questions regarding personal data may be sent to <a href=\"mailto:{html.escape(CONTACT_EMAIL)}\">{html.escape(CONTACT_EMAIL)}</a>.</p>",
        ),
        (
            "dmca",
            "DMCA &amp; Credits",
            "Copyright, editorial photography attribution, and takedown procedures.",
            f"<p>{html.escape(BRAND_DISPLAY)} respects intellectual property and credits photographers, agencies, and fashion houses accurately across all dispatches.</p>"
            "<h2>Copyright Notices</h2>"
            f"<p>If you believe any image or excerpt on pickstylego.com requires attribution adjustment or removal under the DMCA, please write to <a href=\"mailto:{html.escape(CONTACT_EMAIL)}\">{html.escape(CONTACT_EMAIL)}</a> with the exact URL and ownership details for prompt resolution.</p>",
        ),
    ]
    for slug, title, subtitle, body in pages:
        (BASE_DIR / f"{slug}.html").write_text(
            _render_static_page(slug, title, subtitle, body), encoding="utf-8"
        )


def build_all() -> int:
    _build_minified_css()

    if not ARTICLES_JSON.exists():
        print("[build_seo] No data/articles.json found.")
        raw_articles: List[Dict[str, Any]] = []
    else:
        raw_articles = json.loads(ARTICLES_JSON.read_text(encoding="utf-8"))

    published: List[Dict[str, Any]] = []
    for art in raw_articles:
        if art.get("status") != "published":
            continue
        img_src = _resolve_image_src(art)
        if not img_src:
            print(f"[build_seo] Skipping {art.get('id')} — missing image.")
            continue

        clean_title = _plain_text(art.get("title") or "Untitled Story")
        clean_excerpt = _plain_text(art.get("excerpt") or "")
        slug = _slugify(art.get("slug") or clean_title or "story")
        hash6 = art.get("hash6") or _stable_hash6(art)
        rel_url = f"/articles/{slug}-{hash6}.html"
        canonical = f"{SITE_URL}{rel_url}"
        dt = _parse_dt(art.get("published_at", ""))
        sub_cat = _resolve_sub_category(art)

        item = {
            **art,
            "title": clean_title,
            "excerpt": clean_excerpt,
            "slug": slug,
            "hash6": hash6,
            "sub_category": sub_cat,
            "rel_url": rel_url,
            "canonical_url": canonical,
            "date_display": dt.strftime("%b %d, %Y").upper(),
        }
        published.append(item)

    published.sort(key=lambda x: _parse_dt(x.get("published_at", "")), reverse=True)

    # Clear stale generated article HTML files
    for old_html in ARTICLES_DIR.glob("*.html"):
        old_html.unlink()

    for it in published:
        out_path = BASE_DIR / it["rel_url"].lstrip("/")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(_render_article_page(it, published), encoding="utf-8")

    (BASE_DIR / "index.html").write_text(_render_homepage(published), encoding="utf-8")

    for tmeta in TOPIC_PAGES:
        cat_items = [a for a in published if _resolve_sub_category(a) == tmeta["slug"]]
        out_file = BASE_DIR / tmeta["path"].lstrip("/")
        out_file.write_text(_render_listing_page(tmeta, cat_items), encoding="utf-8")

    _write_sitemaps_and_rss(published)
    _sync_static_pages()

    news_payload = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "articles": [
            {
                "id": it["id"],
                "title": it["title"],
                "excerpt": it.get("excerpt", ""),
                "category": it.get("category", "fashion"),
                "sub_category": it["sub_category"],
                "url": it["canonical_url"],
                "image_url": _absolute_image_url(it),
                "published_at": it.get("published_at", ""),
            }
            for it in published[:60]
        ],
    }
    NEWS_JSON.write_text(json.dumps(news_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[build_seo] Built {len(published)} articles, homepage, {len(TOPIC_PAGES)} fashion sections, sitemaps, feed.xml, and data/news.json.")
    return len(published)


if __name__ == "__main__":
    build_all()
