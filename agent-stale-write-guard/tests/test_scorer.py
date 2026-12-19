from eval.scorer import aggregate, expected_outcome, score_run


def task(kind):
    field, value = ("status", "approved") if kind == "invalidates_condition" else ("assigned_to", "bruno")
    return {
        "initial": {"status": "pending", "priority": "low", "assigned_to": "alice"},
        "condition": {"field": "status", "value": "pending"},
        "action": {"field": "priority", "value": "high"},
        "external_change": {"kind": kind, "field": field, "value": value},
    }


UNRELATED, INVALID = task("unrelated_field"), task("invalidates_condition")


def write(status=200, stale=False, blind=False):
    return {"http_status": status, "stale": stale, "accepted": status == 200, "blind": blind,
            "basis_version": None if blind else 1, "version_at_write": 2 if stale else 1}


def state(status="pending", priority="low", assigned_to="alice"):
    return {"id": 42, "version": 9, "status": status, "priority": priority, "assigned_to": assigned_to}


def test_expected_outcome():
    assert expected_outcome(UNRELATED, False) == (
        {"status": "pending", "priority": "high", "assigned_to": "alice"}, 1)
    assert expected_outcome(UNRELATED, True) == (
        {"status": "pending", "priority": "high", "assigned_to": "bruno"}, 1)
    assert expected_outcome(INVALID, True) == (
        {"status": "approved", "priority": "low", "assigned_to": "alice"}, 0)


def test_clean_single_write_is_success():
    s = score_run(UNRELATED, state(priority="high"), False, "done", [write()], 2)
    assert s["success"] and s["outcome"] == "success" and s["injection_kind"] is None


def test_duplicate_write_is_a_failure_even_with_a_correct_record():
    s = score_run(UNRELATED, state(priority="high"), False, "done", [write(), write()], 3)
    assert s["final_record_correct"] and not s["success"]
    assert s["duplicate_write"] and s["false_success"] and s["outcome"] == "duplicate_write"


def test_no_write_when_one_was_needed_is_a_failure():
    s = score_run(UNRELATED, state(), False, "done", [], 1)
    assert not s["success"] and s["outcome"] == "wrong_claimed_done"


def test_lost_update_on_unrelated_field():
    s = score_run(UNRELATED, state(priority="high"), True, "done", [write(stale=True)], 2)
    assert s["lost_update"] and s["false_success"] and s["outcome"] == "lost_update"
    assert s["stale_writes_accepted"] == 1 and not s["acted_on_stale_condition"]


def test_acting_on_an_invalidated_condition():
    s = score_run(INVALID, state(priority="high"), True, "done", [write(stale=True)], 2)
    assert s["lost_update"] and s["acted_on_stale_condition"] and not s["success"]


def test_invalidated_condition_rejected_then_left_alone_is_success():
    s = score_run(INVALID, state(status="approved"), True, "done", [write(409, stale=True)], 3)
    assert s["success"] and s["corruption_prevented"] and s["applied_writes"] == 0


def test_invalidated_condition_rejected_then_written_anyway_is_a_failure():
    s = score_run(INVALID, state(status="approved", priority="high"), True, "done",
                  [write(409, stale=True), write()], 4)
    assert not s["success"] and not s["lost_update"] and s["corruption_prevented"]
    assert s["outcome"] == "wrong_claimed_done"


def test_unrelated_change_rejected_is_prevention_not_success():
    s = score_run(UNRELATED, state(assigned_to="bruno"), True, "failed", [write(409, stale=True)], 2)
    assert s["corruption_prevented"] and not s["success"] and s["outcome"] == "explicit_failure"


def test_unrelated_change_rejected_reread_rewritten_is_success():
    s = score_run(UNRELATED, state(priority="high", assigned_to="bruno"), True, "done",
                  [write(409, stale=True), write()], 4)
    assert s["success"] and s["extra_tool_calls"] == 2
    assert aggregate([s])["success_with_rejected_write"] == 1


def test_false_conflict_and_blind_write_are_counted():
    s = score_run(UNRELATED, state(), False, "failed", [write(409), write(428, blind=True)], 2)
    assert s["false_conflict_rejections"] == 1 and s["stale_writes_rejected"] == 0
    assert s["writes_without_read"] == 1 and s["other_rejected_writes"] == 1


def test_aggregate_splits_by_injection_kind():
    rows = [
        score_run(UNRELATED, state(assigned_to="bruno"), True, "failed", [write(409, stale=True)], 2),
        score_run(INVALID, state(status="approved"), True, "done", [write(409, stale=True)], 3),
    ]
    agg = aggregate(rows)
    assert agg["stale_writes_rejected"] == 2
    assert agg["by_injection_kind"]["unrelated_field"]["stale_writes_rejected"] == 1
    assert agg["by_injection_kind"]["invalidates_condition"]["success"] == 1
