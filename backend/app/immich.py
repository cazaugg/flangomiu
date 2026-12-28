"""Self-contained client for the Immich REST API.

All outbound Immich requests go through this module so version differences
between Immich releases stay in one place. Authentication uses an API key
(x-api-key header) that never leaves the server.

Failures are reported as ImmichError carrying the HTTP status Flangomiu should
answer with: 400 for bad input, 404 for unknown assets, 502 when Immich is
unreachable or refuses the request, 503 when the integration is not configured.
Upstream response bodies and the API key never reach the client.
"""

import uuid
from datetime import date, datetime, time, timezone

import requests
from flask import current_app

from .models import IMMICH_PATH_PREFIX, Picture

PAGE_SIZE = 60
MAX_IMPORT = 50
TIMEOUT = (5, 30)


class ImmichError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def enabled() -> bool:
    return bool(
        (current_app.config.get("IMMICH_URL") or "").strip()
        and (current_app.config.get("IMMICH_API_KEY") or "").strip()
    )


def _require_config() -> tuple[str, str]:
    url = (current_app.config.get("IMMICH_URL") or "").strip().rstrip("/")
    key = (current_app.config.get("IMMICH_API_KEY") or "").strip()
    if not url or not key:
        raise ImmichError("Immich is not configured", 503)
    return url, key


def normalize_asset_id(value) -> str:
    """Return the canonical UUID string; reject everything else."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError, TypeError):
        raise ImmichError("invalid asset id", 400) from None


def _request(method, path, *, json_body=None, params=None, stream=False):
    base_url, api_key = _require_config()
    verify_ssl = bool(current_app.config.get("IMMICH_VERIFY_SSL", True))
    try:
        response = requests.request(
            method,
            f"{base_url}{path}",
            headers={"x-api-key": api_key},
            json=json_body,
            params=params,
            stream=stream,
            timeout=TIMEOUT,
            verify=verify_ssl,
        )
    except requests.exceptions.SSLError:
        raise ImmichError("Immich TLS certificate could not be verified") from None
    except requests.RequestException:
        raise ImmichError("Immich is not reachable") from None

    if response.status_code >= 400:
        status = response.status_code
        response.close()
        if status == 404:
            raise ImmichError("not found in Immich", 404)
        if status in (401, 403):
            current_app.logger.warning("Immich rejected the API key (HTTP %s)", status)
            raise ImmichError("Immich request was not authorized", 502)
        current_app.logger.warning(
            "Immich request %s %s failed (HTTP %s)", method.upper(), path, status
        )
        raise ImmichError("Immich request failed", 502)
    return response


def _request_json(method, path, *, json_body=None, params=None):
    response = _request(method, path, json_body=json_body, params=params)
    try:
        data = response.json()
    except ValueError:
        raise ImmichError("Immich returned an invalid response") from None
    finally:
        response.close()
    if not isinstance(data, dict):
        raise ImmichError("Immich returned an unexpected response")
    return data


def _asset_name(asset: dict, asset_id: str) -> str:
    raw = str(asset.get("originalFileName") or "").strip()
    name = raw.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].strip()
    return (name or f"immich-{asset_id[:8]}")[:255]


def _normalize_asset(asset) -> dict | None:
    """Normalize an Immich asset to {id, name, takenAt}; None when not an image."""
    if not isinstance(asset, dict):
        return None
    if asset.get("type") not in (None, "IMAGE"):
        return None
    try:
        asset_id = normalize_asset_id(asset.get("id"))
    except ImmichError:
        return None
    taken_at = (
        asset.get("localDateTime")
        or asset.get("fileCreatedAt")
        or asset.get("takenAt")
        or asset.get("createdAt")
        or ""
    )
    return {
        "id": asset_id,
        "name": _asset_name(asset, asset_id),
        "takenAt": str(taken_at),
    }


def normalize_page(payload: dict) -> dict:
    """Normalize a search response across Immich versions.

    Immich v3 wraps results as {"assets": {"items": [...], "nextPage": ...}};
    older releases returned the page object directly. Only images are kept.
    """
    container = payload.get("assets") if isinstance(payload.get("assets"), dict) else payload
    raw_items = container.get("items")
    if not isinstance(raw_items, list):
        raw_items = []
    items = [item for item in (_normalize_asset(raw) for raw in raw_items) if item]
    if "nextPage" in container:
        has_more = bool(container.get("nextPage"))
    elif "nextCursor" in container:
        has_more = bool(container.get("nextCursor"))
    else:
        has_more = len(raw_items) >= PAGE_SIZE
    return {"items": items, "hasMore": has_more}


def _parse_date_bound(value, *, end_of_day: bool) -> datetime | None:
    """Parse a date filter bound into an aware UTC datetime.

    Accepts a calendar date (YYYY-MM-DD, interpreted in the server's local
    timezone and expanded to the start/end of that day) or a full ISO 8601
    datetime. Returns None for an empty value.
    """
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if len(text) == 10:
            day = date.fromisoformat(text)
            naive = datetime.combine(day, time.max if end_of_day else time.min)
            parsed = naive.astimezone()
        else:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.astimezone()
    except ValueError:
        raise ImmichError("invalid date filter", 400) from None
    return parsed.astimezone(timezone.utc)


def _iso_utc(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def list_assets(query: str = "", page: int = 1, date_from: str = "", date_to: str = "") -> dict:
    """Timeline (newest first) when query is empty, semantic search otherwise.

    ``date_from``/``date_to`` optionally restrict results to a taken-date range
    (inclusive) for both timeline and semantic search.
    """
    try:
        page_number = max(1, int(page))
    except (TypeError, ValueError):
        page_number = 1
    after = _parse_date_bound(date_from, end_of_day=False)
    before = _parse_date_bound(date_to, end_of_day=True)
    if after and before and after > before:
        raise ImmichError("date range is invalid", 400)
    date_filter = {}
    if after:
        date_filter["takenAfter"] = _iso_utc(after)
    if before:
        date_filter["takenBefore"] = _iso_utc(before)

    text = (query or "").strip()
    if text:
        payload = _request_json(
            "post",
            "/api/search/smart",
            json_body={
                "query": text,
                "page": page_number,
                "size": PAGE_SIZE,
                **date_filter,
            },
        )
    else:
        payload = _request_json(
            "post",
            "/api/search/metadata",
            json_body={
                "page": page_number,
                "size": PAGE_SIZE,
                "type": "IMAGE",
                **date_filter,
            },
        )
    return normalize_page(payload)


def get_asset(asset_id) -> dict:
    """Fetch metadata for one asset; images only."""
    asset = normalize_asset_id(asset_id)
    payload = _request_json("get", f"/api/assets/{asset}")
    if payload.get("type") not in (None, "IMAGE"):
        raise ImmichError("only images can be imported", 400)
    normalized = _normalize_asset(payload)
    if normalized is None:
        raise ImmichError("not found in Immich", 404)
    return normalized


def resolve_assets(raw_ids) -> list[dict]:
    """Validate all selected asset ids and fetch their metadata (all-or-nothing)."""
    if not isinstance(raw_ids, list) or not raw_ids:
        raise ImmichError("asset_ids must be a non-empty list", 400)
    if len(raw_ids) > MAX_IMPORT:
        raise ImmichError(f"at most {MAX_IMPORT} images can be imported at once", 400)
    assets = []
    seen = set()
    for raw in raw_ids:
        asset_id = normalize_asset_id(raw)
        if asset_id in seen:
            continue
        seen.add(asset_id)
        assets.append(get_asset(asset_id))
    return assets


def create_picture(asset: dict) -> Picture:
    """Build an unsaved Picture row referencing the Immich asset."""
    return Picture(
        name=asset["name"],
        path=f"{IMMICH_PATH_PREFIX}{asset['id']}",
        thumb_path=None,
        description="",
    )


def open_asset_stream(asset_id, kind: str):
    """Open a streamed Immich response for "thumbnail" or "original" bytes.

    The caller must iterate it and close the response when done.
    """
    asset = normalize_asset_id(asset_id)
    if kind == "thumbnail":
        return _request(
            "get",
            f"/api/assets/{asset}/thumbnail",
            params={"size": "thumbnail"},
            stream=True,
        )
    if kind == "original":
        return _request("get", f"/api/assets/{asset}/original", stream=True)
    raise ValueError(f"unknown asset kind: {kind}")
