"""
API views for eBay product search.
"""

import logging
from dataclasses import asdict

from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from .ebay_service import EbayAPIError, search_items

logger = logging.getLogger(__name__)


def _parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _parse_int(value: str | None, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


@api_view(["GET"])
def search(request: Request) -> Response:
    """
    GET /api/search/
    Query params:
      q          (str, required)  — search keyword(s)
      page       (int, optional)  — 1-indexed page, default 1
      page_size  (int, optional)  — results per page, default 20, max 50
      min_price  (float, optional)
      max_price  (float, optional)
      condition  (str, optional)  — NEW | USED | UNSPECIFIED
    """
    query = request.query_params.get("q", "").strip()
    if not query:
        return Response({"error": "Query parameter 'q' is required."}, status=400)

    page = _parse_int(request.query_params.get("page"), default=1)
    page_size = _parse_int(request.query_params.get("page_size"), default=20)
    min_price = _parse_float(request.query_params.get("min_price"))
    max_price = _parse_float(request.query_params.get("max_price"))
    condition = request.query_params.get("condition") or None

    try:
        result = search_items(
            query=query,
            page=page,
            page_size=page_size,
            min_price=min_price,
            max_price=max_price,
            condition=condition,
        )
    except EbayAPIError as exc:
        logger.warning("eBay API error for query=%r: %s", query, exc)
        return Response({"error": str(exc)}, status=exc.status_code)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error during search for query=%r", query)
        return Response({"error": "An unexpected error occurred."}, status=500)

    # Serialize dataclasses → plain dict
    payload = {
        "query": query,
        "page": result.page,
        "page_size": result.page_size,
        "total": result.total,
        "has_more": result.has_more,
        "items": [
            {
                "item_id": item.item_id,
                "title": item.title,
                "condition": item.condition,
                "price": {
                    "value": item.price.value,
                    "currency": item.price.currency,
                },
                "image_url": item.image_url,
                "item_url": item.item_url,
                "marketplace": item.marketplace,
                "seller_name": item.seller_name,
            }
            for item in result.items
        ],
    }
    return Response(payload)


@api_view(["GET"])
def health(request: Request) -> Response:
    """Simple health-check — useful for Docker / load-balancer probes."""
    return Response({"status": "ok"})
