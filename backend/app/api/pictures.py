from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    jsonify,
    request,
    send_from_directory,
    stream_with_context,
)

from .. import IMMUTABLE, immich
from ..extensions import db
from ..media import allowed, delete_picture_files, store_picture
from ..models import Picture
from .auth import login_required, write_required

bp = Blueprint("pictures", __name__, url_prefix="/api/pictures")


@bp.get("")
@login_required
def list_pictures():
    pictures = Picture.query.order_by(Picture.id.desc()).all()
    return jsonify({"items": [p.to_dict() for p in pictures]})


def _send(relative_path):
    response = send_from_directory(current_app.config["UPLOAD_FOLDER"], relative_path)
    # Picture URLs are immutable: uploads always create a new id and files
    # are never replaced in place, so browsers may cache them hard.
    response.headers["Cache-Control"] = IMMUTABLE
    return response


def _send_immich(picture, kind):
    try:
        upstream = immich.open_asset_stream(picture.immich_asset_id, kind)
    except immich.ImmichError as error:
        return jsonify({"error": str(error)}), error.status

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


@bp.get("/<int:picture_id>/file")
@login_required
def file(picture_id):
    picture = db.session.get(Picture, picture_id)
    if not picture:
        abort(404)
    if picture.is_immich:
        return _send_immich(picture, "original")
    return _send(picture.path)


@bp.get("/<int:picture_id>/thumb")
@login_required
def thumb(picture_id):
    picture = db.session.get(Picture, picture_id)
    if not picture:
        abort(404)
    if picture.is_immich:
        return _send_immich(picture, "thumbnail")
    return _send(picture.thumb_path or picture.path)


@bp.post("")
@write_required
def upload():
    if "file" not in request.files:
        return jsonify({"error": "file is required"}), 400
    upload_file = request.files["file"]
    if not upload_file.filename or not allowed(upload_file.filename):
        return jsonify({"error": "unsupported file type"}), 400
    picture = store_picture(
        upload_file,
        name=request.form.get("name"),
        description=request.form.get("description") or "",
    )
    db.session.add(picture)
    db.session.commit()
    return jsonify({"picture": picture.to_dict()}), 201


@bp.post("/immich")
@write_required
def import_from_immich():
    data = request.get_json(silent=True) or {}
    try:
        assets = immich.resolve_assets(data.get("asset_ids"))
        pictures = []
        for asset in assets:
            picture = immich.create_picture(asset)
            db.session.add(picture)
            pictures.append(picture)
        db.session.commit()
    except immich.ImmichError as error:
        db.session.rollback()
        return jsonify({"error": str(error)}), error.status
    return jsonify({"pictures": [picture.to_dict() for picture in pictures]}), 201


@bp.patch("/<int:picture_id>")
@write_required
def update_picture(picture_id):
    picture = db.session.get(Picture, picture_id)
    if not picture:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(silent=True) or {}
    if "name" in data:
        picture.name = (data.get("name") or "").strip() or picture.name
    if "description" in data:
        picture.description = data.get("description") or ""
    db.session.commit()
    return jsonify({"picture": picture.to_dict()})


@bp.delete("/<int:picture_id>")
@write_required
def delete_picture(picture_id):
    picture = db.session.get(Picture, picture_id)
    if not picture:
        return jsonify({"error": "not found"}), 404
    delete_picture_files(picture)
    db.session.delete(picture)
    db.session.commit()
    return jsonify({"ok": True})
