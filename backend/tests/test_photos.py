"""Profile photos: upload, serve, replace, remove, and reject bad files."""
import io

from conftest import login as _login, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def _upload(client, headers, data, name="me.png"):
    return client.put("/api/auth/me/photo", headers=headers,
                      data={"photo": (io.BytesIO(data), name)},
                      content_type="multipart/form-data")


def test_upload_replace_and_remove_photo(client):
    make_user("s@x.rw")
    headers = _login(client, "s@x.rw")
    assert client.get("/api/auth/me", headers=headers).get_json()["photo_url"] is None

    res = _upload(client, headers, PNG)
    assert res.status_code == 200
    first_url = res.get_json()["photo_url"]
    served = client.get(first_url)
    assert served.status_code == 200 and served.mimetype == "image/png" and served.data == PNG

    # A new photo gets a new address, and the old one stops working
    second_url = _upload(client, headers, JPEG, "me.jpg").get_json()["photo_url"]
    assert second_url != first_url
    assert client.get(first_url).status_code == 404
    assert client.get(second_url).mimetype == "image/jpeg"

    res = client.delete("/api/auth/me/photo", headers=headers)
    assert res.get_json()["photo_url"] is None
    assert client.get(second_url).status_code == 404


def test_rejects_files_that_are_not_images(client):
    make_user("s@x.rw")
    headers = _login(client, "s@x.rw")
    res = _upload(client, headers, b"<script>alert(1)</script>", "evil.png")
    assert res.status_code == 400
    res = _upload(client, headers, b"\xff\xd8\xff" + b"0" * (2 * 1024 * 1024 + 10), "big.jpg")
    assert res.status_code in (400, 413)
    assert client.put("/api/auth/me/photo", headers=headers).status_code == 400


def test_only_admin_can_remove_someone_elses_photo(client):
    student = make_user("s@x.rw")
    make_user("staff@x.rw", role="staff")
    make_user("admin@x.rw", role="admin")
    _upload(client, _login(client, "s@x.rw"), PNG)

    url = f"/api/users/{student.id}/photo"
    assert client.delete(url, headers=_login(client, "staff@x.rw")).status_code == 403
    res = client.delete(url, headers=_login(client, "admin@x.rw"))
    assert res.status_code == 200 and res.get_json()["photo_url"] is None
