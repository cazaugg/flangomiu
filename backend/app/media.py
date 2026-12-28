import os
import uuid

from flask import current_app
from PIL import Image
from werkzeug.utils import secure_filename

from .models import Picture

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
THUMBNAIL_SIZE = (640, 640)

# Pillow-detected format → the extension the file is stored under. The
# detected format wins over the claimed filename: a valid JPEG named
# photo.png is stored (and served) as .jpg.
FORMAT_EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "GIF": "gif", "WEBP": "webp"}


class InvalidImage(Exception):
    """Raised when an upload does not decode as an allowed image format."""


def allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def verify_image(file) -> str:
    """Check that the upload decodes as an allowed image format.

    Returns the canonical extension of the DETECTED format (the content
    decides, not the filename) and rewinds the stream so the original
    bytes can still be saved afterwards. Raises InvalidImage otherwise.
    """
    extension = None
    try:
        with Image.open(file.stream) as image:
            extension = FORMAT_EXTENSIONS.get(image.format)
            image.verify()
    except Exception:
        raise InvalidImage("not a valid PNG, JPEG, GIF or WEBP image") from None
    finally:
        file.stream.seek(0)
    if extension is None:
        raise InvalidImage("not a valid PNG, JPEG, GIF or WEBP image")
    return extension


def _upload_dir() -> str:
    folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)
    return folder


def make_thumbnail(source: str, destination: str) -> bool:
    """Generate a small JPEG thumbnail. False when the image cannot be decoded."""
    try:
        with Image.open(source) as image:
            image = image.convert("RGB")
            image.thumbnail(THUMBNAIL_SIZE)
            image.save(destination, "JPEG", quality=82)
        return True
    except Exception:
        return False


def store_picture(file, name: str | None = None, description: str = "") -> Picture:
    """Persist an uploaded image (plus thumbnail) and return an unsaved Picture.

    Rejects anything that does not decode as an allowed image format —
    invalid files are never written to disk.
    """
    extension = verify_image(file)
    identifier = uuid.uuid4().hex
    stored_name = f"{identifier}.{extension}"
    thumb_name = f"{identifier}_thumb.jpg"

    folder = _upload_dir()
    original_path = os.path.join(folder, stored_name)
    file.save(original_path)

    thumb_path = os.path.join(folder, thumb_name)
    if not make_thumbnail(original_path, thumb_path):
        # A verified image that still cannot be processed (e.g. a
        # decompression bomb) is not worth keeping.
        for leftover in (original_path, thumb_path):
            try:
                os.remove(leftover)
            except OSError:
                pass
        raise InvalidImage("image could not be processed (too large or unsupported)")

    return Picture(
        name=name or secure_filename(file.filename),
        path=stored_name,
        thumb_path=thumb_name,
        description=description or "",
    )


def delete_picture_files(picture: Picture) -> None:
    if picture.is_immich:
        # Remote pictures never have files on disk; the asset itself stays in
        # Immich (deleting a picture in Flangomiu only drops the reference).
        return
    folder = _upload_dir()
    for relative in {picture.path, picture.thumb_path}:
        if not relative:
            continue
        try:
            os.remove(os.path.join(folder, relative))
        except OSError:
            pass
