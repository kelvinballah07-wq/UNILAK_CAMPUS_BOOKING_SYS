"""Thesis library: library staff add past projects; students read them as page pictures."""
import io

import pymupdf
import pytest
from conftest import login, make_user

from app import rules
from app.extensions import db
from app.models import Thesis, ThesisChunk, User


def make_pdf(pages=3, text="Chapter 1: Introduction. University students depend on the library."):
    doc = pymupdf.open()
    for n in range(pages):
        doc.new_page().insert_text((72, 72), f"{text} Page {n + 1}.")
    data = doc.tobytes()
    doc.close()
    return data


def form(**over):
    data = {"title": "Library and laboratory booking system", "author_name": "Kelvin Ballah",
            "supervisor": "Dr Supervisor", "department": "Computing", "year": "2026",
            "abstract": "A web system for booking library and lab resources.",
            "keywords": "booking, library, QR code", "final_mark": "15", "consent": "1",
            "allow_download": "0"}
    data.update(over)
    pdf = data.pop("pdf", make_pdf())
    data["file"] = (io.BytesIO(pdf), "thesis.pdf")
    return data


@pytest.fixture
def people(app):
    with app.app_context():
        make_user("lib@unilak.ac.rw", role="staff")
        db.session.query(User).filter_by(email="lib@unilak.ac.rw").update({"department": "library"})
        make_user("lab@unilak.ac.rw", role="staff")
        db.session.query(User).filter_by(email="lab@unilak.ac.rw").update({"department": "laboratory"})
        make_user("stu@unilak.ac.rw")
        db.session.commit()


def add(client, headers, **over):
    return client.post("/api/theses", headers=headers, data=form(**over), content_type="multipart/form-data")


def test_librarian_adds_and_student_reads_pictures_not_text(client, app, people):
    lh = login(client, "lib@unilak.ac.rw")
    r = add(client, lh)
    assert r.status_code == 201, r.get_json()
    tid = r.get_json()["id"]
    assert r.get_json()["page_count"] == 3 and r.get_json()["final_mark"] == 15

    sh = login(client, "stu@unilak.ac.rw")
    listed = client.get("/api/theses", headers=sh).get_json()
    [item] = listed["items"]
    assert "final_mark" not in item and listed["can_manage"] is False   # students never see the mark
    assert item["citation"].startswith("Kelvin Ballah (2026). Library and laboratory booking system")
    assert item["keywords"] == ["booking", "library", "QR code"]

    client.post("/api/theses/agreement", headers=sh)
    page = client.get(f"/api/theses/{tid}/pages/1", headers=sh)
    assert page.status_code == 200 and page.mimetype == "image/png"
    assert page.data.startswith(b"\x89PNG")
    assert b"University students" not in page.data          # a picture, no text inside
    assert page.headers["Cache-Control"] == "private, no-store"
    assert client.get(f"/api/theses/{tid}/pages/4", headers=sh).status_code == 404
    # Read online only: no PDF for students
    assert client.get(f"/api/theses/{tid}/download", headers=sh).status_code == 403
    with app.app_context():
        assert db.session.get(Thesis, tid).views == 1


def test_download_only_when_allowed(client, app, people):
    lh = login(client, "lib@unilak.ac.rw")
    tid = add(client, lh, allow_download="1").get_json()["id"]
    sh = login(client, "stu@unilak.ac.rw")
    client.post("/api/theses/agreement", headers=sh)
    got = client.get(f"/api/theses/{tid}/download", headers=sh)
    assert got.status_code == 200 and got.data.startswith(b"%PDF")
    assert "attachment" in got.headers["Content-Disposition"]
    # Staff can switch it back to read online only
    client.patch(f"/api/theses/{tid}", headers=lh, json={"allow_download": False})
    assert client.get(f"/api/theses/{tid}/download", headers=sh).status_code == 403


def test_rules_on_adding(client, app, people):
    lh = login(client, "lib@unilak.ac.rw")
    low = add(client, lh, final_mark="13.5")
    assert low.status_code == 400 and "14" in low.get_json()["error"]
    assert add(client, lh, consent="0").status_code == 400
    assert add(client, lh, pdf=b"not a pdf at all").status_code == 400
    assert add(client, lh, department="Astrology").status_code == 400
    assert add(client, lh, final_mark="21").status_code == 400
    # Students and laboratory staff cannot add
    for who in ("stu@unilak.ac.rw", "lab@unilak.ac.rw"):
        assert add(client, login(client, who)).status_code == 403


def test_large_pdfs_are_stored_in_pieces(client, app, people, monkeypatch):
    monkeypatch.setattr(rules, "THESIS_CHUNK_BYTES", 500)
    lh = login(client, "lib@unilak.ac.rw")
    pdf = make_pdf(pages=5)
    tid = add(client, lh, pdf=pdf, allow_download="1").get_json()["id"]
    with app.app_context():
        assert ThesisChunk.query.filter_by(thesis_id=tid).count() == -(-len(pdf) // 500)
    sh = login(client, "stu@unilak.ac.rw")
    client.post("/api/theses/agreement", headers=sh)
    got = client.get(f"/api/theses/{tid}/download", headers=sh)
    assert got.data == pdf


def test_search_filters_and_removal(client, app, people):
    lh = login(client, "lib@unilak.ac.rw")
    a = add(client, lh).get_json()["id"]
    add(client, lh, title="Household waste sorting in Kigali", department="Environment and development",
        year="2024", keywords="waste, recycling")
    sh = login(client, "stu@unilak.ac.rw")
    titles = lambda q: [t["title"] for t in client.get("/api/theses" + q, headers=sh).get_json()["items"]]  # noqa: E731
    assert titles("?q=recycling") == ["Household waste sorting in Kigali"]
    assert titles("?year=2026") == ["Library and laboratory booking system"]
    assert titles("?department=Computing") == ["Library and laboratory booking system"]
    assert client.delete(f"/api/theses/{a}", headers=sh).status_code == 403
    assert client.delete(f"/api/theses/{a}", headers=lh).status_code == 200
    with app.app_context():
        assert ThesisChunk.query.filter_by(thesis_id=a).count() == 0
    assert len(titles("")) == 1


def test_students_accept_the_agreement_before_reading(client, app, people):
    lh = login(client, "lib@unilak.ac.rw")
    tid = add(client, lh, allow_download="1").get_json()["id"]
    sh = login(client, "stu@unilak.ac.rw")
    detail = client.get(f"/api/theses/{tid}", headers=sh).get_json()
    assert detail["agreement_needed"] is True and "screenshot" in detail["agreement_text"]
    for url in (f"/api/theses/{tid}/pages/1", f"/api/theses/{tid}/download"):
        refused = client.get(url, headers=sh)
        assert refused.status_code == 403 and refused.get_json()["code"] == "agreement_required"
    assert client.post("/api/theses/agreement", headers=sh).status_code == 200
    assert client.get(f"/api/theses/{tid}", headers=sh).get_json()["agreement_needed"] is False
    assert client.get(f"/api/theses/{tid}/pages/1", headers=sh).status_code == 200
    # Library staff never need it
    assert client.get(f"/api/theses/{tid}", headers=lh).get_json()["agreement_needed"] is False


def test_student_pages_carry_their_name_and_differ_from_staff_pages(client, app, people):
    lh = login(client, "lib@unilak.ac.rw")
    tid = add(client, lh).get_json()["id"]
    sh = login(client, "stu@unilak.ac.rw")
    client.post("/api/theses/agreement", headers=sh)
    staff_page = client.get(f"/api/theses/{tid}/pages/1", headers=lh).data
    student_page = client.get(f"/api/theses/{tid}/pages/1", headers=sh).data
    assert student_page != staff_page
    a, b = pymupdf.Pixmap(staff_page), pymupdf.Pixmap(student_page)
    assert (a.width, a.height) == (b.width, b.height)   # same page, stamped, not resized
