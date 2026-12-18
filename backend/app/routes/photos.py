"""Profile photos (Chapter 4, FR19): upload, remove, and serve."""
import secrets

from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import current_user

from ..auth_utils import admin_required, login_required
from ..extensions import db
from ..models import ProfilePhoto, User
from ..utils import ApiError, utcnow

bp = Blueprint("photos", __name__, url_prefix="/api")

MAX_PHOTO_BYTES = 2 * 1024 * 1024


def _image_type(data):
    """Work out the image type from the file's first bytes, not from its name."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _set_photo(user, data, mime):
    if user.photo is None:
        user.photo = ProfilePhoto(mime_type=mime, data=data, updated_at=utcnow())
    else:
        user.photo.mime_type, user.photo.data, user.photo.updated_at = mime, data, utcnow()
    user.photo_key = secrets.token_hex(16)


def _remove_photo(user):
    if user.photo is not None:
        db.session.delete(user.photo)
    user.photo_key = None


@bp.put("/auth/me/photo")
@login_required
def upload_photo():
    file = request.files.get("photo")
    if file is None:
        raise ApiError("Choose a photo to upload.")
    data = file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise ApiError("The photo must be smaller than 2 MB.")
    mime = _image_type(data)
    if mime is None:
        raise ApiError("Upload a JPEG, PNG or WebP image.")
    _set_photo(current_user, data, mime)
    db.session.commit()
    return jsonify(current_user.to_dict())


@bp.delete("/auth/me/photo")
@login_required
def delete_my_photo():
    _remove_photo(current_user)
    db.session.commit()
    return jsonify(current_user.to_dict())


@bp.delete("/users/<int:user_id>/photo")
@admin_required
def delete_user_photo(user_id):
    """Lets an administrator take down an unsuitable photo."""
    user = db.session.get(User, user_id)
    if user is None:
        raise ApiError("User not found.", 404)
    _remove_photo(user)
    db.session.commit()
    return jsonify(user.to_dict())


@bp.get("/photos/<key>")
def serve_photo(key):
    # The key is random and changes on every upload, so it can be cached for a long time
    # and cannot be guessed from a user id.
    user = User.query.filter_by(photo_key=key).first()
    if user is None or user.photo is None:
        raise ApiError("Photo not found.", 404)
    response = Response(user.photo.data, mimetype=user.photo.mime_type)
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
