# eBaySearch

A full-stack web application that lets users search eBay listings in real time using the [eBay Browse API](https://developer.ebay.com/api-docs/buy/browse/overview.html).

**Stack:** Django (Python) · Django REST Framework · React 18

---

## Features

- 🔍 Keyword search with **debounced input** (400 ms) — avoids unnecessary API calls  
- 🎛️ Filters: condition (New / Used / Unspecified) and price range (USD)  
- 📄 **Pagination** with ellipsis for large result sets  
- 🔐 OAuth 2.0 Client Credentials flow, credentials never reach the browser  
- ⚡ **Token caching** — single token reused until near-expiry  
- 💀 Skeleton loading cards, graceful empty and error states  
- 📱 Fully responsive — works on mobile, tablet, desktop  

---

## Project Structure

```
ebay-search/
├── backend/                    # Django project
│   ├── api/
│   │   ├── ebay_service.py     # eBay OAuth + search logic, token cache
│   │   ├── views.py            # REST endpoint: GET /api/search/
│   │   └── urls.py
│   ├── ebay_search/
│   │   ├── settings.py
│   │   └── urls.py
│   ├── tests/
│   │   └── test_ebay.py        # Unit + integration tests
│   ├── manage.py
│   ├── requirements.txt
│   ├── pytest.ini
│   └── .env.example
└── frontend/                   # React application
    ├── src/
    │   ├── components/
    │   │   ├── SearchBar.js    # Input with debounce
    │   │   ├── Filters.js      # Condition + price filters
    │   │   ├── ProductCard.js  # Individual listing card
    │   │   └── Pagination.js   # Page controls
    │   ├── hooks/
    │   │   └── useSearch.js    # All search state + API calls
    │   ├── App.js
    │   ├── App.css
    │   └── index.js
    ├── public/index.html
    ├── package.json
    └── .env.example
```

---

## Prerequisites

| Tool | Version |
|------|---------|
| Python | 3.11 + |
| pip | latest |
| Node.js | 18 + |
| npm | 9 + |

---

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/ebay-search.git
cd ebay-search
```

### 2. eBay Developer credentials

1. Go to [developer.ebay.com](https://developer.ebay.com) and sign up / log in.
2. Create an application under **My Account → Application Keysets**.
3. Copy your **Client ID** and **Client Secret** (Sandbox or Production).

### 3. Backend

```bash
cd backend

# Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# ↑ Edit .env and fill in EBAY_CLIENT_ID and EBAY_CLIENT_SECRET
```

**`.env` values:**

```ini
EBAY_CLIENT_ID=your-client-id
EBAY_CLIENT_SECRET=your-client-secret
EBAY_ENVIRONMENT=sandbox          # switch to "production" for live data
DJANGO_SECRET_KEY=change-me-to-a-random-string
DEBUG=True
CORS_ALLOWED_ORIGINS=http://localhost:3000
```

Start the Django dev server:

```bash
python manage.py runserver
# API available at http://localhost:8000/api/search/?q=laptop
```

### 4. Frontend

```bash
cd ../frontend

npm install

cp .env.example .env
# In development the "proxy" field in package.json handles routing,
# so no changes are needed for local dev.

npm start
# React dev server at http://localhost:3000
```

---

## Running Tests

```bash
cd backend
source venv/bin/activate
pytest
```
Add USE_MOCK_DATA = True if Sandbox Api Key is not working 

The test suite covers:
- Token cache validity (hit / miss / expiry)
- Response normalization (field mapping, defaults, `has_more` logic)
- View-layer: missing query → 400, eBay errors propagate status codes, health check
- Token fetch: cached token skips HTTP, missing credentials → 503

---

## API Reference

### `GET /api/search/`

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| `q` | string | ✅ | Search keyword(s) |
| `page` | int | — | Page number (default: 1) |
| `page_size` | int | — | Results per page, max 50 (default: 20) |
| `min_price` | float | — | Minimum price in USD |
| `max_price` | float | — | Maximum price in USD |
| `condition` | string | — | `NEW`, `USED`, or `UNSPECIFIED` |

**Example response:**
```json
{
  "query": "mechanical keyboard",
  "page": 1,
  "page_size": 20,
  "total": 1482,
  "has_more": true,
  "items": [
    {
      "item_id": "v1|123456789|0",
      "title": "Keychron K2 Wireless Mechanical Keyboard",
      "condition": "New",
      "price": { "value": "89.99", "currency": "USD" },
      "image_url": "https://i.ebayimg.com/...",
      "item_url": "https://www.ebay.com/itm/123456789",
      "marketplace": "US",
      "seller_name": "techdeals99"
    }
  ]
}
```

### `GET /api/health/`

Returns `{"status": "ok"}` — useful for Docker health checks or uptime monitors.

---

## Tradeoffs & Design Decisions

### Token caching
I used a **module-level singleton** (`_TokenCache` dataclass) rather than Django's cache framework or Redis. This is intentional for simplicity: the token is process-scoped, meaning multiple Gunicorn workers would each hold their own token — at most one HTTP call per worker on startup, which is acceptable. For a multi-process production environment, migrating to `django.core.cache` (backed by Redis or Memcached) would be a one-function change in `ebay_service.py`.

### Response normalization
The eBay Browse API returns a large, nested payload. I map only the fields the UI needs into typed dataclasses (`ListingItem`, `Price`, `SearchResult`). This decouples the frontend contract from eBay's API shape — if eBay renames a field, only `_normalize()` changes.

### Search debounce
The React `useSearch` hook exposes both an immediate `search()` and a debounced path through `SearchBar` (400 ms delay). This eliminates chatty requests while the user is still typing.

### Sandbox vs Production
The `EBAY_ENVIRONMENT` env var controls which eBay API base URLs are used. The sandbox environment returns synthetic data — useful for testing without hitting rate limits.

### No database
Product listings are ephemeral by nature; there's nothing worth persisting. Removing Django's database entirely (or keeping SQLite as a no-op) keeps the setup minimal.

---

## What I'd Improve With More Time

1. **Redis token cache** — replace the in-memory singleton with a shared cache so all Gunicorn workers share one token.
2. **Rate limiting** — add `django-ratelimit` on `/api/search/` to protect the eBay quota.
3. **Search history** — store recent queries in `localStorage` for quick re-runs.
4. **Image fallback CDN** — proxy eBay images through the backend to avoid CORS issues with some sandbox images.
5. **End-to-end tests** — Playwright or Cypress tests covering the full search → results → pagination flow.
6. **Live deployment** — Dockerfile + `docker-compose.yml` for a one-command local start, plus a Render/Railway deploy config.
7. **Infinite scroll** — replace pagination with IntersectionObserver-based infinite scroll for a more modern UX.

---

## Security Notes

- **Client credentials live only on the server.** The frontend never sees `EBAY_CLIENT_ID` or `EBAY_CLIENT_SECRET`.
- `.env` files are listed in `.gitignore` — only `.env.example` (with placeholder values) is committed.
- CORS is restricted to the origins listed in `CORS_ALLOWED_ORIGINS`.
- `DEBUG=False` must be set and `ALLOWED_HOSTS` tightened before any production deployment.

---

## License

MIT
"# Ebay_search" 
