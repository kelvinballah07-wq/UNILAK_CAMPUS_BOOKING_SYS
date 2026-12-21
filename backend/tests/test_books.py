from app.books import BOOK_LOAN_DAYS, seed_books
from app.models import Resource


def test_seed_books_adds_100_once(app):
    with app.app_context():
        assert "Added 100 books" in seed_books()
        assert "Added 0 books" in seed_books()
        books = Resource.query.filter_by(resource_type="book").all()
        assert len(books) == 100 and len({b.name for b in books}) == 100
        assert all(b.area == "library" and b.is_equipment and b.max_hours == BOOK_LOAN_DAYS * 24
                   for b in books)


def test_books_can_be_found_by_author(app, client):
    from app.extensions import db
    from app.models import User
    with app.app_context():
        seed_books()
        u = User(full_name="Reader", email="reader@unilak.ac.rw", role="student", email_verified=True)
        u.set_password("Password123")
        db.session.add(u)
        db.session.commit()
    token = client.post("/api/auth/login", json={"email": "reader@unilak.ac.rw",
                                                 "password": "Password123"}).get_json()["token"]
    found = client.get("/api/resources?q=Sommerville",
                       headers={"Authorization": f"Bearer {token}"}).get_json()
    assert [r["name"] for r in found] == ["Software Engineering"]
