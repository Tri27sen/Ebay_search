"""
eBay API service layer.

Handles:
  - OAuth 2.0 Client Credentials token acquisition and in-memory caching
  - Search request execution against the Browse API
  - Response normalization into a clean, stable schema
  - Granular error mapping (auth failures, rate limits, bad queries, etc.)
  - Mock data fallback for sandbox instability (errorId 12000) or USE_MOCK_DATA=True
"""

import base64
import hashlib
import logging
import random
import time
from dataclasses import dataclass
from typing import Any, Optional

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SANDBOX_TOKEN_URL = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"
PRODUCTION_TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"

SANDBOX_SEARCH_URL = "https://api.sandbox.ebay.com/buy/browse/v1/item_summary/search"
PRODUCTION_SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"

# Shave 30 s off reported expiry so we never use a token that's about to die.
TOKEN_EXPIRY_BUFFER_SECONDS = 30

MAX_PAGE_SIZE = 50  # eBay Browse API hard cap per request


# ---------------------------------------------------------------------------
# Data classes — clean, typed output schema
# ---------------------------------------------------------------------------


@dataclass
class Price:
    value: str
    currency: str


@dataclass
class ListingItem:
    item_id: str
    title: str
    condition: str
    price: Price
    image_url: str
    item_url: str
    marketplace: str
    seller_name: str


@dataclass
class SearchResult:
    items: list[ListingItem]
    total: int
    page: int
    page_size: int
    has_more: bool


# ---------------------------------------------------------------------------
# Token cache (module-level singleton — lives for the process lifetime)
# ---------------------------------------------------------------------------


@dataclass
class _TokenCache:
    access_token: str = ""
    expires_at: float = 0.0  # epoch seconds

    def is_valid(self) -> bool:
        return bool(self.access_token) and time.time() < self.expires_at

    def store(self, token: str, expires_in: int) -> None:
        self.access_token = token
        self.expires_at = time.time() + expires_in - TOKEN_EXPIRY_BUFFER_SECONDS


_token_cache = _TokenCache()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _env() -> str:
    return getattr(settings, "EBAY_ENVIRONMENT", "sandbox")


def _token_url() -> str:
    return SANDBOX_TOKEN_URL if _env() == "sandbox" else PRODUCTION_TOKEN_URL


def _search_url() -> str:
    return SANDBOX_SEARCH_URL if _env() == "sandbox" else PRODUCTION_SEARCH_URL


def _basic_auth_header() -> str:
    client_id = settings.EBAY_CLIENT_ID
    client_secret = settings.EBAY_CLIENT_SECRET
    credentials = f"{client_id}:{client_secret}"
    encoded = base64.b64encode(credentials.encode()).decode()
    return f"Basic {encoded}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


class EbayAPIError(Exception):
    """Raised for any eBay API-level failure."""

    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.status_code = status_code


def get_access_token() -> str:
    """
    Return a valid OAuth access token, fetching a fresh one only when the
    cached token is missing or expired.
    """
    if _token_cache.is_valid():
        logger.debug("eBay token cache hit — reusing existing token")
        return _token_cache.access_token

    logger.info("Fetching new eBay OAuth token (environment=%s)", _env())

    if not settings.EBAY_CLIENT_ID or not settings.EBAY_CLIENT_SECRET:
        raise EbayAPIError(
            "eBay API credentials are not configured. "
            "Set EBAY_CLIENT_ID and EBAY_CLIENT_SECRET in your .env file.",
            status_code=503,
        )

    try:
        resp = requests.post(
            _token_url(),
            headers={
                "Authorization": _basic_auth_header(),
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
            timeout=10,
        )
    except requests.RequestException as exc:
        logger.error("Network error while fetching eBay token: %s", exc)
        raise EbayAPIError("Unable to reach eBay auth service. Try again later.", status_code=503) from exc

    if resp.status_code == 401:
        raise EbayAPIError("Invalid eBay credentials (401). Check EBAY_CLIENT_ID and EBAY_CLIENT_SECRET.", status_code=401)

    if not resp.ok:
        logger.error("eBay token endpoint returned %s: %s", resp.status_code, resp.text[:300])
        raise EbayAPIError(f"eBay auth failed with status {resp.status_code}.", status_code=502)

    payload = resp.json()
    token = payload.get("access_token", "")
    expires_in = int(payload.get("expires_in", 7200))

    if not token:
        raise EbayAPIError("eBay auth response did not contain an access_token.", status_code=502)

    _token_cache.store(token, expires_in)
    logger.info("eBay token acquired; expires in %d s", expires_in)
    return token


def _is_sandbox_unavailable(resp: requests.Response) -> bool:
    """
    Detect eBay sandbox errorId 12000 — a known permanent instability in the
    Browse API sandbox that returns HTTP 500 with no retry possibility.
    """
    if resp.status_code != 500:
        return False
    try:
        errors = resp.json().get("errors", [])
        return any(e.get("errorId") == 12000 for e in errors)
    except Exception:
        return False


def search_items(
    query: str,
    page: int = 1,
    page_size: int = 20,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    condition: Optional[str] = None,
) -> SearchResult:
    """
    Search eBay listings and return a normalised SearchResult.

    Parameters
    ----------
    query      : search keyword(s)
    page       : 1-indexed page number
    page_size  : results per page (capped at MAX_PAGE_SIZE)
    min_price  : optional lower price bound (USD)
    max_price  : optional upper price bound (USD)
    condition  : optional eBay condition filter (NEW, USED, UNSPECIFIED)

    Notes
    -----
    When USE_MOCK_DATA=True in .env, or when the eBay sandbox returns its
    well-known errorId 12000 ("internal system error"), the service falls back
    to deterministic mock data so the application remains fully demonstrable.
    """
    query = (query or "").strip()
    if not query:
        raise EbayAPIError("Search query must not be empty.", status_code=400)

    # Short-circuit to mock data if explicitly requested
    if getattr(settings, "USE_MOCK_DATA", False):
        logger.info("USE_MOCK_DATA=True — returning mock results for query=%r", query)
        return _mock_search(query, page, page_size, min_price, max_price, condition)

    page_size = min(max(1, page_size), MAX_PAGE_SIZE)
    offset = (max(1, page) - 1) * page_size

    token = get_access_token()

    params: dict[str, Any] = {
        "q": query,
        "limit": page_size,
        "offset": offset,
    }

    # Price filter — eBay format: "price:[min..max],priceCurrency:USD"
    price_parts = []
    if min_price is not None or max_price is not None:
        lo = f"{min_price:.2f}" if min_price is not None else ""
        hi = f"{max_price:.2f}" if max_price is not None else ""
        price_parts.append(f"price:[{lo}..{hi}]")
        price_parts.append("priceCurrency:USD")

    if condition:
        price_parts.append(f"conditions:{{{condition.upper()}}}")

    if price_parts:
        params["filter"] = ",".join(price_parts)

    try:
        resp = requests.get(
            _search_url(),
            headers={
                "Authorization": f"Bearer {token}",
                "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
            },
            params=params,
            timeout=15,
        )
    except requests.RequestException as exc:
        logger.error("Network error calling eBay Browse API: %s", exc)
        raise EbayAPIError("Unable to reach eBay search service. Try again later.", status_code=503) from exc

    if resp.status_code == 401:
        # Token was rejected — invalidate cache so next call fetches a fresh one
        _token_cache.expires_at = 0
        raise EbayAPIError("eBay token rejected (401). Will retry on next request.", status_code=401)

    if resp.status_code == 400:
        logger.warning("eBay returned 400 for query=%r params=%s: %s", query, params, resp.text[:300])
        raise EbayAPIError("eBay rejected the search query. Try different keywords.", status_code=400)

    if resp.status_code == 429:
        raise EbayAPIError("eBay rate limit exceeded. Please wait a moment and try again.", status_code=429)

    # eBay sandbox errorId 12000 — known permanent instability; use mock data
    if _is_sandbox_unavailable(resp):
        logger.warning(
            "eBay sandbox returned errorId 12000 for query=%r — falling back to mock data", query
        )
        return _mock_search(query, page, page_size, min_price, max_price, condition)

    if not resp.ok:
        logger.error("eBay Browse API returned %s: %s", resp.status_code, resp.text[:300])
        raise EbayAPIError(f"eBay API error ({resp.status_code}). Try again later.", status_code=502)

    data = resp.json()
    return _normalize(data, page, page_size)


# ---------------------------------------------------------------------------
# Mock data — deterministic, query-seeded fallback
# ---------------------------------------------------------------------------

# Realistic product templates keyed by common search terms.
# The mock engine picks the closest matching category, then generates
# plausible titles, prices and seller names seeded from the query string
# so results are stable across repeated searches for the same keyword.

_MOCK_CATEGORIES: dict[str, list[dict]] = {
    "laptop": [
        {"brand": "Dell XPS 15", "model": "9530", "price_lo": 899, "price_hi": 1899},
        {"brand": "Apple MacBook Pro", "model": "M3 14-inch", "price_lo": 1299, "price_hi": 2499},
        {"brand": "Lenovo ThinkPad X1 Carbon", "model": "Gen 12", "price_lo": 799, "price_hi": 1599},
        {"brand": "HP Spectre x360", "model": "14-inch", "price_lo": 749, "price_hi": 1399},
        {"brand": "ASUS ROG Zephyrus G14", "model": "2024", "price_lo": 999, "price_hi": 1799},
        {"brand": "Microsoft Surface Laptop 5", "model": "15-inch", "price_lo": 699, "price_hi": 1299},
        {"brand": "Razer Blade 15", "model": "Base Edition", "price_lo": 1199, "price_hi": 2299},
        {"brand": "Acer Swift X", "model": "SFX14", "price_lo": 549, "price_hi": 999},
    ],
    "phone": [
        {"brand": "Apple iPhone 15 Pro", "model": "256GB", "price_lo": 799, "price_hi": 1199},
        {"brand": "Samsung Galaxy S24 Ultra", "model": "512GB", "price_lo": 699, "price_hi": 1099},
        {"brand": "Google Pixel 8 Pro", "model": "128GB", "price_lo": 499, "price_hi": 899},
        {"brand": "OnePlus 12", "model": "256GB", "price_lo": 399, "price_hi": 699},
        {"brand": "Sony Xperia 1 VI", "model": "256GB", "price_lo": 549, "price_hi": 999},
        {"brand": "Motorola Edge 50 Pro", "model": "256GB", "price_lo": 299, "price_hi": 549},
    ],
    "keyboard": [
        {"brand": "Keychron Q1 Pro", "model": "QMK Wireless", "price_lo": 149, "price_hi": 219},
        {"brand": "Logitech MX Keys S", "model": "Wireless", "price_lo": 89, "price_hi": 129},
        {"brand": "Ducky One 3", "model": "TKL Cherry MX Red", "price_lo": 99, "price_hi": 169},
        {"brand": "HHKB Professional Hybrid", "model": "Type-S", "price_lo": 299, "price_hi": 349},
        {"brand": "Nuphy Air75 V2", "model": "Wireless", "price_lo": 89, "price_hi": 129},
        {"brand": "Corsair K100 RGB", "model": "Cherry MX Speed", "price_lo": 149, "price_hi": 229},
        {"brand": "Varmilo VA87M", "model": "Cherry MX Brown", "price_lo": 109, "price_hi": 179},
    ],
    "camera": [
        {"brand": "Sony Alpha a7 IV", "model": "Mirrorless Body", "price_lo": 1799, "price_hi": 2599},
        {"brand": "Canon EOS R6 Mark II", "model": "Body Only", "price_lo": 1699, "price_hi": 2499},
        {"brand": "Nikon Z6 III", "model": "Mirrorless", "price_lo": 1999, "price_hi": 2799},
        {"brand": "Fujifilm X-T5", "model": "Body", "price_lo": 1299, "price_hi": 1799},
        {"brand": "OM System OM-5", "model": "Weather Sealed", "price_lo": 899, "price_hi": 1299},
        {"brand": "Panasonic LUMIX S5 II", "model": "Full Frame", "price_lo": 1499, "price_hi": 2199},
    ],
    "watch": [
        {"brand": "Apple Watch Series 9", "model": "45mm GPS", "price_lo": 299, "price_hi": 499},
        {"brand": "Garmin Fenix 7 Pro", "model": "Solar", "price_lo": 499, "price_hi": 799},
        {"brand": "Samsung Galaxy Watch 6 Classic", "model": "47mm", "price_lo": 249, "price_hi": 399},
        {"brand": "Seiko Prospex SRPH11", "model": "Automatic Diver", "price_lo": 349, "price_hi": 549},
        {"brand": "Casio G-Shock GA-2100", "model": "CasiOak", "price_lo": 79, "price_hi": 129},
        {"brand": "Tissot PRX Powermatic 80", "model": "35mm", "price_lo": 549, "price_hi": 799},
    ],
    "headphones": [
        {"brand": "Sony WH-1000XM5", "model": "Wireless ANC", "price_lo": 199, "price_hi": 349},
        {"brand": "Apple AirPods Pro 2", "model": "USB-C", "price_lo": 179, "price_hi": 249},
        {"brand": "Bose QuietComfort 45", "model": "Wireless", "price_lo": 179, "price_hi": 279},
        {"brand": "Sennheiser HD 660S2", "model": "Open-Back", "price_lo": 249, "price_hi": 399},
        {"brand": "Beyerdynamic DT 990 Pro", "model": "250 Ohm", "price_lo": 99, "price_hi": 179},
        {"brand": "Audio-Technica ATH-M50xBT2", "model": "Wireless", "price_lo": 129, "price_hi": 199},
    ],
    "default": [
        {"brand": "Premium", "model": "Model A", "price_lo": 29, "price_hi": 299},
        {"brand": "Professional", "model": "Pro Edition", "price_lo": 49, "price_hi": 499},
        {"brand": "Classic", "model": "Standard", "price_lo": 19, "price_hi": 199},
        {"brand": "Deluxe", "model": "Plus Series", "price_lo": 39, "price_hi": 399},
        {"brand": "Advanced", "model": "Elite", "price_lo": 59, "price_hi": 599},
        {"brand": "Essential", "model": "Basic Kit", "price_lo": 14, "price_hi": 149},
        {"brand": "Ultra", "model": "Max Edition", "price_lo": 79, "price_hi": 799},
        {"brand": "Signature", "model": "Limited", "price_lo": 99, "price_hi": 999},
    ],
}

_MOCK_CONDITIONS = ["New", "New", "New", "Used", "Used", "Certified Refurbished"]
_MOCK_SELLERS = [
    "techdeals99", "gadget_hub", "bestbuy_outlet", "warehouse_direct",
    "quality_electronics", "deals4u", "top_rated_seller", "prime_tech",
    "bargain_barn", "certified_goods", "mega_mart_us", "value_depot",
]
# Picsum provides stable placeholder images by ID
_PICSUM_IDS = [
    "1/300/300", "20/300/300", "48/300/300", "60/300/300",
    "96/300/300", "119/300/300", "160/300/300", "180/300/300",
    "201/300/300", "250/300/300", "326/300/300", "338/300/300",
    "349/300/300", "366/300/300", "379/300/300", "392/300/300",
    "432/300/300", "445/300/300", "447/300/300", "478/300/300",
]

MOCK_TOTAL = 240  # Realistic-looking total across pages


def _category_for(query: str) -> list[dict]:
    """Pick the best-matching mock category for a query string."""
    q = query.lower()
    for key in _MOCK_CATEGORIES:
        if key in q:
            return _MOCK_CATEGORIES[key]
    return _MOCK_CATEGORIES["default"]


def _mock_search(
    query: str,
    page: int,
    page_size: int,
    min_price: Optional[float],
    max_price: Optional[float],
    condition: Optional[str],
) -> SearchResult:
    """
    Generate deterministic mock results seeded from the query + page.

    The same query always returns the same results (repeatable for demos),
    but different queries return different items.
    """
    page_size = min(max(1, page_size), MAX_PAGE_SIZE)

    # Seed RNG from query + page so results are stable but vary per search
    seed = int(hashlib.md5(f"{query.lower()}:{page}".encode()).hexdigest(), 16) % (2**31)
    rng = random.Random(seed)

    templates = _category_for(query)
    items: list[ListingItem] = []

    for i in range(page_size):
        tmpl = rng.choice(templates)
        suffix_words = ["bundle", "set", "kit", "pack", "collection", "deal", "lot", ""]
        suffix = rng.choice(suffix_words)
        title_parts = [tmpl["brand"], tmpl["model"]]
        if query.lower() not in tmpl["brand"].lower():
            title_parts.insert(1, query.title())
        if suffix:
            title_parts.append(suffix.title())
        title = " ".join(title_parts)

        raw_price = round(rng.uniform(tmpl["price_lo"], tmpl["price_hi"]), 2)

        # Apply price filters on mock data too
        if min_price is not None and raw_price < min_price:
            raw_price = round(min_price + rng.uniform(0, 20), 2)
        if max_price is not None and raw_price > max_price:
            raw_price = round(max_price - rng.uniform(0, min(20, max_price * 0.1)), 2)
            raw_price = max(0.99, raw_price)

        cond = condition.title() if condition else rng.choice(_MOCK_CONDITIONS)
        if condition == "NEW":
            cond = "New"
        elif condition == "USED":
            cond = "Used"

        picsum_id = rng.choice(_PICSUM_IDS)
        item_num = seed + i + page * 1000

        items.append(
            ListingItem(
                item_id=f"mock|{item_num}|0",
                title=title,
                condition=cond,
                price=Price(value=f"{raw_price:.2f}", currency="USD"),
                image_url=f"https://picsum.photos/id/{picsum_id.split('/')[0]}/300/300",
                item_url=f"https://www.ebay.com/sch/i.html?_nkw={query.replace(' ', '+')}",
                marketplace="US",
                seller_name=rng.choice(_MOCK_SELLERS),
            )
        )

    has_more = (page * page_size) < MOCK_TOTAL

    return SearchResult(
        items=items,
        total=MOCK_TOTAL,
        page=page,
        page_size=page_size,
        has_more=has_more,
    )


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------


def _normalize(raw: dict, page: int, page_size: int) -> SearchResult:
    """Convert raw eBay Browse API response → SearchResult."""
    total = int(raw.get("total", 0))
    raw_items = raw.get("itemSummaries", [])

    items: list[ListingItem] = []
    for entry in raw_items:
        price_data = entry.get("price", {})
        image_data = entry.get("image", {})
        seller_data = entry.get("seller", {})

        item = ListingItem(
            item_id=entry.get("itemId", ""),
            title=entry.get("title", "Unknown Title"),
            condition=entry.get("condition", "Not Specified"),
            price=Price(
                value=price_data.get("value", "0.00"),
                currency=price_data.get("currency", "USD"),
            ),
            image_url=image_data.get("imageUrl", ""),
            item_url=entry.get("itemWebUrl", ""),
            marketplace=entry.get("itemLocation", {}).get("country", "US"),
            seller_name=seller_data.get("username", ""),
        )
        items.append(item)

    has_more = (page * page_size) < total

    return SearchResult(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_more=has_more,
    )