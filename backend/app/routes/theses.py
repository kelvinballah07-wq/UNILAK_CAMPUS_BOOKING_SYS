"""Thesis library: past final-year projects that students can read for guidance.

Library staff add a thesis with its PDF. Students read it page by page as pictures rendered on
the server, so a "read online only" thesis never sends its PDF or its text to the browser: there
is nothing to highlight, copy or save. Download is offered only where the author allowed it.
"""
import threading
from collections import OrderedDict
from datetime import datetime

import pymupdf
from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import current_user

from .. import rules
from ..auth_utils import login_required
from ..extensions import db
from ..models import Thesis, ThesisChunk
from ..utils import ApiError, local_str, utcnow

bp = Blueprint("theses", __name__, url_prefix="/api/theses")

WATERMARK = "UNILAK - for reading only"


def _can_manage(user):
    """Library staff and administrators look after the thesis library."""
    return user.role == "admin" or (user.role == "staff" and user.handles("library"))


def _manager_required():
    if not _can_manage(current_user):
        raise ApiError("Only library staff can manage the thesis library.", 403)


def _thesis(thesis_id):
    thesis = db.session.get(Thesis, thesis_id)
    if thesis is None:
        raise ApiError("Thesis not found.", 404)
    return thesis


# ---------- reading the stored PDF, with small in-memory caches ----------

_lock = threading.Lock()
_pdf_cache = OrderedDict()    # thesis key -> PDF bytes (the last few opened)
_page_cache = OrderedDict()   # (thesis key..., page) -> PNG bytes
PDF_CACHE_SIZE = 3
PAGE_CACHE_SIZE = 80


def _remember(cache, key, value, size):
    with _lock:
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > size:
            cache.popitem(last=False)


def _recall(cache, key):
    with _lock:
        if key in cache:
            cache.move_to_end(key)
            return cache[key]
    return None


def _key(thesis):
    """Cache key: the id plus the upload time, so a cached file can never belong to another thesis."""
    return (thesis.id, thesis.created_at.isoformat() if thesis.created_at else "", thesis.file_size)


def _forget(thesis_id):
    with _lock:
        for cache in (_pdf_cache, _page_cache):
            for key in [k for k in cache if k[0] == thesis_id]:
                cache.pop(key, None)


def _pdf_bytes(thesis):
    data = _recall(_pdf_cache, _key(thesis))
    if data is None:
        data = b"".join(chunk.data for chunk in thesis.chunks.order_by(ThesisChunk.seq))
        _remember(_pdf_cache, _key(thesis), data, PDF_CACHE_SIZE)
    return data


def _render_page(thesis, number):
    key = (*_key(thesis), number)
    png = _recall(_page_cache, key)
    if png is not None:
        return png
    with pymupdf.open(stream=_pdf_bytes(thesis), filetype="pdf") as doc:
        page = doc[number - 1]
        rect = page.rect
        # The watermark is drawn into the page image itself, so it cannot be hidden in the browser
        try:
            centre = pymupdf.Point(rect.width / 2, rect.height / 2)
            size = max(18, rect.width / 16)
            page.insert_text(pymupdf.Point(rect.width * 0.12, rect.height / 2), WATERMARK,
                             fontsize=size, color=(0.45, 0.45, 0.45), fill_opacity=0.16,
                             morph=(centre, pymupdf.Matrix(-35)))
        except Exception:  # noqa: BLE001 - a page that refuses the watermark still renders
            pass
        zoom = rules.THESIS_PAGE_ZOOM
        png = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
    _remember(_page_cache, key, png, PAGE_CACHE_SIZE)
    return png


def _personal_mark(user):
    """Who is reading, and when: drawn into every page a student opens."""
    parts = [user.full_name]
    if user.reg_number:
        parts.append(user.reg_number)
    parts.append(local_str(utcnow(), "%d %b %Y %H:%M"))
    return "  |  ".join(parts)


def _stamp(png, mark):
    """Tile the reader's name, registration number and the time diagonally across the page picture.
    It is part of the image the server sends, so it shows in any screenshot or photo of the page
    and cannot be removed in the browser."""
    with pymupdf.open() as doc:
        base = pymupdf.Pixmap(png)
        width, height = base.width, base.height
        page = doc.new_page(width=width, height=height)
        page.insert_image(page.rect, stream=png)
        size = max(14, width / 46)
        centre = pymupdf.Point(width / 2, height / 2)
        step_y = size * 5.2
        line = (mark + "      ") * 3
        y = -height * 0.4
        row = 0
        while y < height * 1.4:
            x = -width * 0.5 + (row % 2) * size * 6
            try:
                page.insert_text(pymupdf.Point(x, y), line, fontsize=size, color=(0.55, 0.1, 0.1),
                                 fill_opacity=0.13, morph=(centre, pymupdf.Matrix(-30)))
            except Exception:  # noqa: BLE001 - never fail a page over its watermark
                break
            y += step_y
            row += 1
        return page.get_pixmap(alpha=False).tobytes("png")


# ---------- routes ----------

@bp.get("")
@login_required
def list_theses():
    query = Thesis.query
    search = (request.args.get("q") or "").strip()
    if search:
        query = query.filter(Thesis.title.icontains(search, autoescape=True)
                             | Thesis.keywords.icontains(search, autoescape=True)
                             | Thesis.author_name.icontains(search, autoescape=True)
                             | Thesis.abstract.icontains(search, autoescape=True))
    if request.args.get("department"):
        query = query.filter(Thesis.department == request.args["department"])
    if (request.args.get("year") or "").isdigit():
        query = query.filter(Thesis.year == int(request.args["year"]))
    staff = _can_manage(current_user)
    items = query.order_by(Thesis.year.desc(), Thesis.title).limit(500).all()
    years = sorted({y for (y,) in db.session.query(Thesis.year).distinct()}, reverse=True)
    return jsonify({"items": [t.to_dict(staff_view=staff) for t in items],
                    "departments": list(rules.THESIS_DEPARTMENTS), "years": years,
                    "can_manage": staff})


@bp.get("/<int:thesis_id>")
@login_required
def get_thesis(thesis_id):
    thesis = _thesis(thesis_id)
    data = thesis.to_dict(staff_view=_can_manage(current_user))
    data["can_manage"] = _can_manage(current_user)
    data["agreement_needed"] = _agreement_needed(current_user)
    data["agreement_text"] = rules.THESIS_TERMS
    return jsonify(data)


def _agreement_needed(user):
    """Students accept the reading agreement once before their first thesis; staff look after the library."""
    return not _can_manage(user) and user.thesis_terms_at is None


@bp.post("/agreement")
@login_required
def accept_agreement():
    if current_user.thesis_terms_at is None:
        current_user.thesis_terms_at = utcnow()
        db.session.commit()
    return jsonify({"message": "Thank you. You can now read the thesis library.",
                    "accepted_at": current_user.thesis_terms_at.isoformat()})


def _text(data, key, label, limit, required=True):
    value = " ".join((data.get(key) or "").split())
    if required and not value:
        raise ApiError(f"Enter the {label}.")
    if len(value) > limit:
        raise ApiError(f"Keep the {label} under {limit} characters.")
    return value or None


@bp.post("")
@login_required
def add_thesis():
    _manager_required()
    form = request.form
    title = _text(form, "title", "thesis title", 255)
    author = _text(form, "author_name", "student name", 120)
    supervisor = _text(form, "supervisor", "supervisor", 120, required=False)
    department = form.get("department") or ""
    if department not in rules.THESIS_DEPARTMENTS:
        raise ApiError("Choose a department from the list.")
    try:
        year = int(form.get("year") or 0)
    except ValueError:
        year = 0
    if not 1990 <= year <= datetime.now().year + 1:
        raise ApiError("Choose the year the thesis was submitted.")
    abstract = (form.get("abstract") or "").strip()
    if not abstract:
        raise ApiError("Enter the abstract.")
    if len(abstract) > 5000:
        raise ApiError("Keep the abstract under 5,000 characters.")
    keywords = _text(form, "keywords", "keywords", 255, required=False)
    try:
        mark = float((form.get("final_mark") or "").replace(",", "."))
    except ValueError:
        raise ApiError("Enter the final mark out of 20.") from None
    if not 0 <= mark <= 20:
        raise ApiError("The final mark must be between 0 and 20.")
    if mark < rules.THESIS_MIN_MARK:
        raise ApiError(f"Only theses marked {rules.THESIS_MIN_MARK} out of 20 or higher can be added.")
    if form.get("consent") not in ("1", "true", "on", "yes"):
        raise ApiError("Confirm that the author agreed in writing to share this thesis.")

    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise ApiError("Choose the thesis PDF.")
    data = upload.read(rules.THESIS_MAX_BYTES + 1)
    if len(data) > rules.THESIS_MAX_BYTES:
        raise ApiError("The PDF must be smaller than 20 MB.", 413)
    if not data.startswith(b"%PDF"):
        raise ApiError("The file must be a PDF.")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ApiError("This PDF is password-protected. Upload a copy without a password.")
            pages = doc.page_count
    except ApiError:
        raise
    except Exception:  # noqa: BLE001
        raise ApiError("This PDF could not be opened. Check the file and try again.") from None
    if pages < 1:
        raise ApiError("This PDF has no pages.")

    thesis = Thesis(title=title, author_name=author, supervisor=supervisor, department=department,
                    year=year, abstract=abstract, keywords=keywords, final_mark=round(mark, 2),
                    allow_download=form.get("allow_download") in ("1", "true", "on", "yes"),
                    consent_confirmed=True, file_name=upload.filename[:255], file_size=len(data),
                    page_count=pages, added_by=current_user.id, created_at=utcnow())
    db.session.add(thesis)
    db.session.flush()
    size = rules.THESIS_CHUNK_BYTES
    for seq, start in enumerate(range(0, len(data), size)):
        db.session.add(ThesisChunk(thesis_id=thesis.id, seq=seq, data=data[start:start + size]))
    db.session.commit()
    return jsonify(thesis.to_dict(staff_view=True)), 201


@bp.patch("/<int:thesis_id>")
@login_required
def update_thesis(thesis_id):
    _manager_required()
    thesis = _thesis(thesis_id)
    data = request.get_json(silent=True) or {}
    if "allow_download" in data:
        thesis.allow_download = bool(data["allow_download"])
    db.session.commit()
    return jsonify(thesis.to_dict(staff_view=True))


@bp.delete("/<int:thesis_id>")
@login_required
def remove_thesis(thesis_id):
    _manager_required()
    thesis = _thesis(thesis_id)
    db.session.delete(thesis)
    db.session.commit()
    _forget(thesis_id)
    return jsonify({"message": "The thesis was removed from the library."})


@bp.get("/<int:thesis_id>/pages/<int:number>")
@login_required
def page_image(thesis_id, number):
    """One page as a watermarked picture. No text layer, so nothing to highlight or copy."""
    thesis = _thesis(thesis_id)
    if _agreement_needed(current_user):
        raise ApiError("Accept the reading agreement before opening a thesis.", 403, code="agreement_required")
    if not 1 <= number <= thesis.page_count:
        raise ApiError("That page does not exist.", 404)
    if number == 1:
        thesis.views += 1
        db.session.commit()
    png = _render_page(thesis, number)
    if not _can_manage(current_user):
        png = _stamp(png, _personal_mark(current_user))
    response = Response(png, mimetype="image/png")
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Content-Disposition"] = "inline"
    return response


@bp.get("/<int:thesis_id>/download")
@login_required
def download(thesis_id):
    thesis = _thesis(thesis_id)
    if not thesis.allow_download and not _can_manage(current_user):
        raise ApiError("This thesis can only be read online.", 403)
    if _agreement_needed(current_user):
        raise ApiError("Accept the reading agreement before opening a thesis.", 403, code="agreement_required")
    thesis.downloads += 1
    db.session.commit()
    safe = "".join(c for c in thesis.title if c.isalnum() or c in " -_")[:80].strip() or "thesis"
    response = Response(_pdf_bytes(thesis), mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="{safe}.pdf"'
    response.headers["Cache-Control"] = "private, no-store"
    return response
