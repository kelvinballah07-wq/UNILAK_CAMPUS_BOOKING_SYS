"""Students choose how long they need an item, in hours or days."""
from conftest import login, make_resource, make_user, slot

from app.extensions import db
from app.utils import duration_text


def _book(client, headers, resource, hours_from_now, length):
    start, end = slot(hours_from_now, length)
    return client.post("/api/bookings", headers=headers,
                       json={"resource_id": resource.id, "start_time": start, "end_time": end})


def test_duration_text():
    assert duration_text(1) == "1 hour"
    assert duration_text(12) == "12 hours"
    assert duration_text(24) == "1 day"
    assert duration_text(36) == "1 day 12 hours"
    assert duration_text(72) == "3 days"


def test_equipment_can_be_lent_for_days_up_to_its_limit(client):
    make_user("s@x.rw")
    make_user("t@x.rw")
    kit = make_resource("Arduino kit", max_hours=72)      # up to 3 days
    library_projector = make_resource("Projector", max_hours=48)
    library_projector.area = "library"
    db.session.commit()
    s = login(client, "s@x.rw")

    three_days = _book(client, s, kit, 24, 72)
    assert three_days.status_code == 201, three_days.get_json()
    too_long = _book(client, s, kit, 200, 96)
    assert too_long.status_code == 400 and "3 days" in too_long.get_json()["error"]
    assert _book(client, s, library_projector, 30, 48).status_code == 201

    # The 3-day loan blocks the whole period for everyone else, including its last day
    other = login(client, "t@x.rw")
    clash = _book(client, other, kit, 24 + 60, 2)
    assert clash.status_code == 409
    assert _book(client, other, kit, 24 + 72, 2).status_code == 201


def test_only_equipment_may_be_set_to_days(client):
    make_user("staff@x.rw", role="staff")
    staff = login(client, "staff@x.rw")
    room = make_resource("Study room", equipment=False)
    kit = make_resource("Kit")

    res = client.put(f"/api/resources/{room.id}", headers=staff, json={"max_hours": 48})
    assert res.status_code == 400 and "Only equipment" in res.get_json()["error"]
    assert client.put(f"/api/resources/{room.id}", headers=staff, json={"max_hours": 8}).status_code == 200
    db.session.rollback()
    assert client.put(f"/api/resources/{kit.id}", headers=staff, json={"max_hours": 7 * 24}).status_code == 200
    assert client.put(f"/api/resources/{kit.id}", headers=staff, json={"max_hours": 15 * 24}).status_code == 400
