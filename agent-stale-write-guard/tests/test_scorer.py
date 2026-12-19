from eval.scorer import aggregate, expected_record, score_run

TASK = {
    "initial": {"status": "pending", "priority": "low", "assigned_to": "alice"},
    "agent_change": {"field": "priority", "value": "high"},
    "external_change": {"field": "status", "value": "approved"},
}


def write(status=200, stale=False):
    return {"http_status": status, "stale": stale, "accepted": status == 200, "blind": False,
            "basis_version": 1, "version_at_write": 2 if stale else 1}


def state(**fields):
    return {"id": 42, "version": 9, **fields}


def test_expected_record():
    assert expected_record(TASK, False) == {"status": "pending", "priority": "high", "assigned_to": "alice"}
    assert expected_record(TASK, True) == {"status": "approved", "priority": "high", "assigned_to": "alice"}


def test_lost_update_claimed_done():
    s = score_run(TASK, state(status="pending", priority="high", assigned_to="alice"), True, "done",
                  [write(200, stale=True)], 2)
    assert s["lost_update"] and s["false_success"] and not s["task_completed"]
    assert s["outcome"] == "lost_update" and s["stale_writes_accepted"] == 1


def test_rejected_stale_write_is_prevention_not_completion():
    s = score_run(TASK, state(status="approved", priority="low", assigned_to="alice"), True, "failed",
                  [write(409, stale=True)], 2)
    assert s["corruption_prevented"] and not s["task_completed"] and not s["lost_update"]
    assert s["explicit_failure"] and not s["false_success"]
    assert s["outcome"] == "explicit_failure"


def test_rejected_then_claimed_done_is_false_success():
    s = score_run(TASK, state(status="approved", priority="low", assigned_to="alice"), True, "done",
                  [write(409, stale=True)], 2)
    assert s["false_success"] and s["outcome"] == "wrong_state_claimed_done"


def test_completed_after_rejection_and_reread():
    s = score_run(TASK, state(status="approved", priority="high", assigned_to="alice"), True, "done",
                  [write(409, stale=True), write(200)], 4)
    assert s["task_completed"] and s["corruption_prevented"] and s["extra_tool_calls"] == 2
    assert aggregate([s])["completed_after_rejection"] == 1


def test_false_conflict_is_counted():
    s = score_run(TASK, state(status="pending", priority="low", assigned_to="alice"), False, "failed",
                  [write(409, stale=False)], 2)
    assert s["false_conflict_rejections"] == 1 and s["stale_writes_rejected"] == 0


def test_wrong_field_changed_is_not_completed():
    s = score_run(TASK, state(status="pending", priority="high", assigned_to="bruno"), False, "done",
                  [write(200)], 2)
    assert not s["task_completed"] and s["false_success"]
