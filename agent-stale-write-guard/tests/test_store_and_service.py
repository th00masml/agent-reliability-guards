import threading

import pytest
from fastapi.testclient import TestClient

from service.app import create_app
from service.store import TicketStore

RECORD = {"status": "pending", "priority": "low", "assigned_to": "alice"}


@pytest.fixture
def store(tmp_path):
    s = TicketStore(str(tmp_path / "t.sqlite"))
    s.insert(42, **RECORD)
    return s


def client(store, guard):
    return TestClient(create_app(store, guard))


def test_ordinary_write_succeeds_without_guard(store):
    r = client(store, False).put("/tickets/42", json={**RECORD, "priority": "high"})
    assert r.status_code == 200
    assert store.get(42) == {"id": 42, **RECORD, "priority": "high", "version": 2}


def test_ordinary_write_succeeds_with_guard(store):
    r = client(store, True).put("/tickets/42", json={**RECORD, "priority": "high", "expected_version": 1})
    assert r.status_code == 200
    assert store.get(42)["priority"] == "high"
    assert store.get(42)["version"] == 2


def test_stale_unguarded_write_overwrites_newer_data(store):
    http = client(store, False)
    seen = http.get("/tickets/42").json()                       # agent reads version 1
    store.write_if_version(42, "approved", "low", "alice", 1)    # someone else approves
    r = http.put("/tickets/42", json={"status": seen["status"], "priority": "high",
                                      "assigned_to": seen["assigned_to"]})
    assert r.status_code == 200                                  # the service says OK
    assert store.get(42)["status"] == "pending"                  # and the approval is gone


def test_guarded_stale_write_is_rejected_and_changes_nothing(store):
    http = client(store, True)
    seen = http.get("/tickets/42").json()
    store.write_if_version(42, "approved", "low", "alice", 1)
    before = store.get(42)
    r = http.put("/tickets/42", json={"status": seen["status"], "priority": "high",
                                      "assigned_to": seen["assigned_to"],
                                      "expected_version": seen["version"]})
    assert r.status_code == 409
    assert r.json()["error"] == "version_conflict"
    assert store.get(42) == before


def test_guarded_write_without_version_is_rejected(store):
    before = store.get(42)
    r = client(store, True).put("/tickets/42", json={**RECORD, "priority": "high"})
    assert r.status_code == 428
    assert store.get(42) == before


def test_valid_sequential_guarded_writes_are_not_rejected(store):
    http = client(store, True)
    for step, priority in enumerate(["medium", "high", "urgent"], start=1):
        version = http.get("/tickets/42").json()["version"]
        assert version == step
        r = http.put("/tickets/42", json={**RECORD, "priority": priority, "expected_version": version})
        assert r.status_code == 200
    assert store.get(42)["priority"] == "urgent"


def test_concurrent_guarded_writes_with_same_version_cannot_both_succeed(tmp_path):
    path = str(tmp_path / "race.sqlite")
    TicketStore(path).insert(7, **RECORD)
    writers = 16
    barrier = threading.Barrier(writers)
    results = []

    def write(i):
        own = TicketStore(path)          # separate connection per writer
        barrier.wait()
        results.append(own.write_if_version(7, "open", "high", f"writer{i}", expected_version=1))

    threads = [threading.Thread(target=write, args=(i,)) for i in range(writers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count(True) == 1
    assert TicketStore(path).get(7)["version"] == 2


def test_missing_ticket_and_bad_values_are_loud(store):
    assert client(store, False).get("/tickets/1").status_code == 404
    r = client(store, False).put("/tickets/42", json={**RECORD, "priority": "extreme"})
    assert r.status_code == 422
