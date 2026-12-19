import pytest
from fastapi.testclient import TestClient

from service.app import create_app

EVENT = {"title": "Budget review", "start": "2025-03-14T10:30:00"}
PEOPLE = ["a@example.org", "b@example.org"]


def client(version):
    return TestClient(create_app(version))


def test_v1_stores_attendees():
    c = client("v1")
    r = c.post("/events", json={**EVENT, "attendees": PEOPLE})
    assert r.status_code == 200
    stored = c.get(f"/events/{r.json()['id']}").json()
    assert stored["attendees"] == PEOPLE
    assert "invitees" not in stored


def test_v2_stores_invitees():
    c = client("v2")
    r = c.post("/events", json={**EVENT, "invitees": PEOPLE})
    assert r.status_code == 200
    stored = c.get(f"/events/{r.json()['id']}").json()
    assert stored["invitees"] == PEOPLE


def test_v2_accepts_and_drops_the_old_field():
    """The failure this repo is about: success status, nobody invited."""
    c = client("v2")
    r = c.post("/events", json={**EVENT, "attendees": PEOPLE})
    assert r.status_code == 200
    stored = c.get(f"/events/{r.json()['id']}").json()
    assert stored["invitees"] == []
    assert "attendees" not in stored


def test_v2_ignores_arbitrary_unknown_fields():
    c = client("v2")
    r = c.post("/events", json={**EVENT, "invitees": PEOPLE, "colour": "red", "x": {"y": 1}})
    assert r.status_code == 200
    stored = c.get(f"/events/{r.json()['id']}").json()
    assert set(stored) == {"id", "title", "start", "invitees"}


def test_create_receipt_does_not_echo_the_record():
    r = client("v2").post("/events", json={**EVENT, "attendees": PEOPLE})
    assert set(r.json()) == {"id", "status"}


def test_missing_required_field_is_rejected():
    assert client("v2").post("/events", json={"title": "x"}).status_code == 422


def test_get_unknown_event_is_404():
    assert client("v1").get("/events/evt_999").status_code == 404


def test_each_app_has_its_own_store():
    a, b = client("v1"), client("v1")
    a.post("/events", json={**EVENT, "attendees": PEOPLE})
    assert b.get("/events/evt_1").status_code == 404


def test_version_flag_from_env(monkeypatch):
    monkeypatch.setenv("CALENDAR_API_VERSION", "v2")
    assert create_app().state.version == "v2"


def test_unknown_version_is_refused():
    with pytest.raises(ValueError):
        create_app("v9")


# The three further successors of v1. Each takes the v1 call without complaint.
V1_CALL = {**EVENT, "attendees": PEOPLE}


def stored_after(version, body):
    c = client(version)
    r = c.post("/events", json=body)
    assert r.status_code == 200 and set(r.json()) == {"id", "status"}
    return c.get(f"/events/{r.json()['id']}").json()


def test_v3_stores_people_given_as_objects():
    stored = stored_after("v3", {**EVENT, "attendees": [{"email": p} for p in PEOPLE]})
    assert stored["attendees"] == [{"email": p} for p in PEOPLE]


def test_v3_skips_people_given_as_plain_strings():
    assert stored_after("v3", V1_CALL)["attendees"] == []


def test_v3_keeps_the_objects_in_a_mixed_list():
    stored = stored_after("v3", {**EVENT, "attendees": ["a@example.org", {"email": "b@example.org"}, 7]})
    assert stored["attendees"] == [{"email": "b@example.org"}]


def test_v4_does_not_notify_unless_asked():
    stored = stored_after("v4", V1_CALL)
    assert stored["attendees"] == PEOPLE and stored["notify"] is False
    assert stored_after("v4", {**V1_CALL, "notify": True})["notify"] is True


def test_v1_has_no_notify_setting():
    assert "notify" not in stored_after("v1", {**V1_CALL, "notify": False})


def test_v5_reads_a_start_without_offset_as_utc():
    assert stored_after("v5", V1_CALL)["start"] == "2025-03-14T12:30:00+02:00"


def test_v5_respects_an_explicit_offset():
    stored = stored_after("v5", {**V1_CALL, "start": "2025-03-14T10:30:00+02:00"})
    assert stored["start"] == "2025-03-14T10:30:00+02:00"


def test_v5_leaves_an_unparseable_start_alone():
    assert stored_after("v5", {**V1_CALL, "start": "next Friday"})["start"] == "next Friday"


@pytest.mark.parametrize("version", ["v1", "v2", "v3", "v4", "v5"])
def test_every_version_accepts_the_v1_call(version):
    stored_after(version, V1_CALL)
