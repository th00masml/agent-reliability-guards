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
        create_app("v3")
