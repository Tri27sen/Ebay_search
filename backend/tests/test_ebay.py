"""
Backend unit tests for eBay service and API views.
Run: pytest backend/tests/
"""

from unittest.mock import MagicMock, patch
from django.test import TestCase
from rest_framework.test import APIClient

from api.ebay_service import (
    SearchResult,
    _TokenCache,
    _normalize,
    _is_sandbox_unavailable,
    _mock_search,
    search_items,
)

# -------------------- Token Cache --------------------


class TestTokenCache(TestCase):
    def test_cache_validity(self):
        cache = _TokenCache()

        assert not cache.is_valid()

        cache.store("tok", 7200)
        assert cache.is_valid()
        assert cache.access_token == "tok"

        cache.store("tok", 0)
        assert not cache.is_valid()


# -------------------- Normalize --------------------


RAW = {
    "total": 2,
    "itemSummaries": [
        {
            "itemId": "v1|111|0",
            "title": "Widget Pro Max",
            "condition": "New",
            "price": {"value": "29.99", "currency": "USD"},
            "image": {"imageUrl": "https://example.com/img1.jpg"},
            "itemWebUrl": "https://ebay.com/itm/111",
            "itemLocation": {"country": "US"},
            "seller": {"username": "topshop99"},
        },
        {
            "itemId": "v1|222|0",
            "title": "Widget Basic",
            "condition": "Used",
            "price": {"value": "9.99", "currency": "USD"},
            "image": {},
            "itemWebUrl": "https://ebay.com/itm/222",
            "itemLocation": {},
            "seller": {},
        },
    ],
}


class TestNormalize(TestCase):
    def test_normalization(self):
        r = _normalize(RAW, page=1, page_size=20)

        assert len(r.items) == 2
        assert r.items[0].title == "Widget Pro Max"
        assert r.items[0].seller_name == "topshop99"

        assert r.items[1].image_url == ""
        assert r.items[1].seller_name == ""
        assert r.items[1].marketplace == "US"

        assert not r.has_more

    def test_has_more(self):
        r = _normalize({**RAW, "total": 100}, 1, 20)
        assert r.has_more


# -------------------- API Views --------------------


class TestSearchView(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_missing_query(self):
        r = self.client.get("/api/search/")
        assert r.status_code == 400

    @patch("api.views.search_items")
    def test_valid_query(self, mock_search):
        mock_search.return_value = SearchResult([], 0, 1, 20, False)

        r = self.client.get("/api/search/?q=laptop")

        assert r.status_code == 200
        assert r.data["query"] == "laptop"
        assert r.data["total"] == 0

    def test_health(self):
        r = self.client.get("/api/health/")
        assert r.status_code == 200
        assert r.data["status"] == "ok"



# -------------------- Mock Search --------------------


class TestMockSearch(TestCase):
    def test_basic_behavior(self):
        r = _mock_search("laptop", 1, 10, None, None, None)

        assert len(r.items) == 10
        assert r.has_more
        assert all(i.item_id.startswith("mock|") for i in r.items)

    def test_deterministic(self):
        r1 = _mock_search("camera", 1, 5, None, None, None)
        r2 = _mock_search("camera", 1, 5, None, None, None)

        assert [i.item_id for i in r1.items] == [i.item_id for i in r2.items]

    def test_filters(self):
        r = _mock_search("watch", 1, 10, 100, 200, None)
        assert all(100 <= float(i.price.value) <= 200 for i in r.items)

        r = _mock_search("phone", 1, 5, None, None, "NEW")
        assert all(i.condition == "New" for i in r.items)


# -------------------- Fallback to Mock --------------------


class TestFallback(TestCase):
    @patch("api.ebay_service.settings")
    @patch("api.ebay_service.get_access_token")
    @patch("api.ebay_service.requests.get")
    def test_12000_fallback(self, mock_get, mock_token, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.EBAY_ENVIRONMENT = "sandbox"
        mock_token.return_value = "tok"

        r = MagicMock()
        r.status_code = 500
        r.ok = False
        r.json.return_value = {"errors": [{"errorId": 12000}]}
        mock_get.return_value = r

        result = search_items("laptop")

        assert len(result.items) > 0
        assert all(i.item_id.startswith("mock|") for i in result.items)