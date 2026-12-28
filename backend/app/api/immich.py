from flask import Blueprint, Response, jsonify, request, stream_with_context

from .. import IMMUTABLE, immich
from .auth import login_required

bp = Blueprint("immich", __name__, url_prefix="/api/immich")


def _error(error: immich.ImmichError):
    return jsonify({"error": str(error)}), error.status


@bp.get("/assets")
@login_required
def list_assets():
    try:
        result = immich.list_assets(
            query=request.args.get("q") or "",
            page=request.args.get("page") or 1,
            date_from=request.args.get("from") or "",
            date_to=request.args.get("to") or "",
        )
    except immich.ImmichError as error:
        return _error(error)
    return jsonify(result)


@bp.get("/thumb/<asset_id>")
@login_required
def thumb(asset_id):
    try:
        upstream = immich.open_asset_stream(asset_id, "thumbnail")
    except immich.ImmichError as error:
        return _error(error)

    def generate():
        try:
            for chunk in upstream.iter_content(chunk_size=64 * 1024):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    response = Response(
        stream_with_context(generate()),
        content_type=upstream.headers.get("Content-Type") or "application/octet-stream",
    )
    length = upstream.headers.get("Content-Length")
    if length and length.isdigit():
        response.headers["Content-Length"] = length
    response.headers["Cache-Control"] = IMMUTABLE
    return response
