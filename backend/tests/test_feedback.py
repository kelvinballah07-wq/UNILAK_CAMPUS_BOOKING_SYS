"""Staff feedback sent with an approval or rejection reaches the student as a message."""
from conftest import login, make_resource, make_user, slot


def _request(client, headers, resource, hours_from_now):
    start, end = slot(hours_from_now)
    res = client.post("/api/bookings", headers=headers,
                      json={"resource_id": resource.id, "start_time": start, "end_time": end})
    assert res.status_code == 201, res.get_json()
    return res.get_json()["id"]


def test_library_and_lab_staff_send_feedback_with_their_decision(client):
    make_user("s@x.rw")
    make_user("librarian@x.rw", role="staff", name="Library Desk")
    make_user("labtech@x.rw", role="staff", name="Lab Technician")
    room = make_resource("Group Study Room A", equipment=False, approval=True)
    scope = make_resource("Microscope", approval=True)
    student = login(client, "s@x.rw")

    first = _request(client, student, room, 24)
    second = _request(client, student, scope, 30)

    approved = client.post(f"/api/bookings/{first}/decide", headers=login(client, "librarian@x.rw"),
                           json={"approve": True, "note": "Please bring your student card."})
    assert approved.status_code == 200
    assert approved.get_json()["decision_note"] == "Please bring your student card."
    rejected = client.post(f"/api/bookings/{second}/decide", headers=login(client, "labtech@x.rw"),
                           json={"approve": False, "note": "The microscope is reserved\n for a class."})
    assert rejected.status_code == 200

    notes = client.get("/api/notifications", headers=student).get_json()
    assert notes["unread"] == 2
    by_kind = {n["kind"]: n for n in notes["items"]}
    assert by_kind["approved"]["feedback"] == "Please bring your student card."
    assert by_kind["approved"]["sender"]["full_name"] == "Library Desk"
    assert by_kind["rejected"]["feedback"] == "The microscope is reserved for a class."
    assert by_kind["rejected"]["sender"]["full_name"] == "Lab Technician"
    # The main line stays short; the feedback is shown separately as a message
    assert "Reason" not in by_kind["rejected"]["message"]

    # The student also sees it on My bookings
    mine = {b["id"]: b for b in client.get("/api/bookings/mine", headers=student).get_json()}
    assert mine[first]["decided_by"] == "Library Desk"
    assert mine[first]["decision_note"] == "Please bring your student card."


def test_feedback_is_optional_and_limited_in_length(client):
    make_user("s@x.rw")
    make_user("staff@x.rw", role="staff")
    room = make_resource("Room", equipment=False, approval=True)
    student, staff = login(client, "s@x.rw"), login(client, "staff@x.rw")

    one = _request(client, student, room, 24)
    too_long = client.post(f"/api/bookings/{one}/decide", headers=staff,
                           json={"approve": True, "note": "x" * 501})
    assert too_long.status_code == 400
    assert client.post(f"/api/bookings/{one}/decide", headers=staff,
                       json={"approve": True, "note": "   "}).status_code == 200
    note = client.get("/api/notifications", headers=student).get_json()["items"][0]
    assert note["feedback"] is None and note["sender"]["full_name"]
