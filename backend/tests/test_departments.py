"""Library staff handle library bookings; laboratory staff handle laboratory bookings."""
from conftest import login, make_resource, make_user, slot

from app.extensions import db
from app.models import Notification, Resource


def _staff(email, department):
    user = make_user(email, role="staff")
    user.department = department
    db.session.commit()
    return user


def _library_item(name="Projector"):
    item = make_resource(name, approval=True)
    item.area = "library"
    db.session.commit()
    return item


def _request(client, headers, resource, hours):
    start, end = slot(hours)
    res = client.post("/api/bookings", headers=headers,
                      json={"resource_id": resource.id, "start_time": start, "end_time": end})
    assert res.status_code == 201, res.get_json()
    return res.get_json()["id"]


def test_each_desk_only_receives_and_decides_its_own_requests(client):
    make_user("s@x.rw")
    librarian = _staff("librarian@x.rw", "library")
    labtech = _staff("labtech@x.rw", "laboratory")
    make_user("admin@x.rw", role="admin")
    projector = _library_item()
    scope = make_resource("Microscope", approval=True)  # laboratory
    student = login(client, "s@x.rw")
    lib_id = _request(client, student, projector, 24)
    lab_id = _request(client, student, scope, 30)

    # New-request notifications go only to the right desk
    lib_notes = [n.message for n in Notification.query.filter_by(user_id=librarian.id)]
    lab_notes = [n.message for n in Notification.query.filter_by(user_id=labtech.id)]
    assert len(lib_notes) == 1 and "Projector" in lib_notes[0]
    assert len(lab_notes) == 1 and "Microscope" in lab_notes[0]

    lib, lab, admin = login(client, "librarian@x.rw"), login(client, "labtech@x.rw"), login(client, "admin@x.rw")
    assert [b["id"] for b in client.get("/api/bookings/pending", headers=lib).get_json()] == [lib_id]
    assert [b["id"] for b in client.get("/api/bookings/pending", headers=lab).get_json()] == [lab_id]
    assert len(client.get("/api/bookings/pending", headers=admin).get_json()) == 2

    # Neither desk can decide the other's request
    wrong = client.post(f"/api/bookings/{lab_id}/decide", headers=lib, json={"approve": True})
    assert wrong.status_code == 403 and "laboratory" in wrong.get_json()["error"]
    assert client.post(f"/api/bookings/{lib_id}/decide", headers=lab, json={"approve": True}).status_code == 403
    assert client.post(f"/api/bookings/{lib_id}/cancel", headers=lab).status_code == 403
    assert client.post(f"/api/bookings/{lib_id}/decide", headers=lib, json={"approve": True}).status_code == 200
    assert client.post(f"/api/bookings/{lab_id}/decide", headers=admin, json={"approve": False}).status_code == 200


def test_desk_scans_and_resource_management_stay_in_their_area(client):
    _staff("librarian@x.rw", "library")
    projector = _library_item()
    lib = login(client, "librarian@x.rw")
    scope = make_resource("Microscope")

    res = client.post("/api/scan", headers=lib, json={"code": scope.qr_token})
    assert res.status_code == 403 and "laboratory desk" in res.get_json()["error"]
    assert client.post(f"/api/resources/{scope.id}/flag", headers=lib, json={}).status_code == 403
    assert client.put(f"/api/resources/{scope.id}", headers=lib, json={"max_hours": 2}).status_code == 403
    assert client.put(f"/api/resources/{projector.id}", headers=lib, json={"max_hours": 2}).status_code == 200
    # Cannot move its own item into the other area, or create one there
    assert client.put(f"/api/resources/{projector.id}", headers=lib, json={"area": "laboratory"}).status_code == 403
    db.session.rollback()
    assert db.session.get(Resource, projector.id).area == "library"
    created = client.post("/api/resources", headers=lib, json={
        "name": "Oscilloscope", "area": "laboratory", "resource_type": "equipment"})
    assert created.status_code == 403


def test_admin_sets_staff_department_and_unassigned_staff_see_both(client):
    staff = make_user("new.staff@x.rw", role="staff")
    student = make_user("s@x.rw")
    make_user("admin@x.rw", role="admin")
    admin = login(client, "admin@x.rw")

    assert client.get("/api/auth/me", headers=login(client, "new.staff@x.rw")).get_json()["department"] is None
    _library_item()
    make_resource("Microscope", approval=True)
    s = login(client, "s@x.rw")
    _request(client, s, Resource.query.filter_by(name="Projector").first(), 24)
    _request(client, s, Resource.query.filter_by(name="Microscope").first(), 30)
    assert len(client.get("/api/bookings/pending", headers=login(client, "new.staff@x.rw")).get_json()) == 2

    res = client.put(f"/api/users/{staff.id}", headers=admin, json={"department": "laboratory"})
    assert res.status_code == 200 and res.get_json()["department"] == "laboratory"
    assert len(client.get("/api/bookings/pending", headers=login(client, "new.staff@x.rw")).get_json()) == 1
    assert client.put(f"/api/users/{staff.id}", headers=admin, json={"department": "kitchen"}).status_code == 400
    assert client.put(f"/api/users/{student.id}", headers=admin, json={"department": "library"}).status_code == 400
