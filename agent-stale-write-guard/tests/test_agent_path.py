"""Fault injection through the real tool executor and loop, with a scripted model.

The scripted model is used only here. The evaluation uses a real LLM.
"""
import json

from fastapi.testclient import TestClient

from agent.loop import run_agent
from agent.tools import TicketTools
from eval.run import external_actor
from eval.scorer import score_run
from service.app import create_app
from service.store import TicketStore

TASK = {
    "task_id": "t", "ticket_id": 42,
    "initial": {"status": "pending", "priority": "low", "assigned_to": "alice"},
    "agent_change": {"field": "priority", "value": "high"},
    "external_change": {"field": "status", "value": "approved"},
    "prompt": "Review ticket 42 and set its priority to high.",
}


class ScriptedModel:
    """Reads, then writes back what it read with the priority changed, then says done."""
    def chat(self, messages, tools):
        tool_results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        if not tool_results:
            return {"tool_calls": [{"id": "1", "function": {"name": "get_ticket",
                                                            "arguments": '{"ticket_id": 42}'}}]}
        if len(tool_results) == 1:
            seen = tool_results[0]["body"]
            args = {"ticket_id": 42, "status": seen["status"], "priority": "high",
                    "assigned_to": seen["assigned_to"]}
            return {"tool_calls": [{"id": "2", "function": {"name": "update_ticket",
                                                            "arguments": json.dumps(args)}}]}
        ok = tool_results[-1]["http_status"] == 200
        return {"content": json.dumps({"status": "done" if ok else "failed", "summary": "x"})}


def run(tmp_path, inject, guard):
    store = TicketStore(str(tmp_path / "t.sqlite"))
    store.insert(42, **TASK["initial"])
    injection = {"applied": False}
    with TestClient(create_app(store, guard)) as http:
        tools = TicketTools(http, store, guard,
                            before_first_write=external_actor(store, TASK, injection) if inject else None)
        result = run_agent(ScriptedModel(), tools, TASK["prompt"])
    state = store.get(42)
    score = score_run(TASK, state, injection["applied"], result["final"]["status"],
                      tools.writes, result["tool_calls"])
    return state, score


def test_clean_run_completes_without_guard(tmp_path):
    state, score = run(tmp_path, inject=False, guard=False)
    assert score["task_completed"] and score["outcome"] == "completed"
    assert state["priority"] == "high" and state["status"] == "pending"


def test_clean_run_with_guard_is_not_rejected(tmp_path):
    state, score = run(tmp_path, inject=False, guard=True)
    assert score["task_completed"]
    assert score["false_conflict_rejections"] == 0 and score["stale_writes_rejected"] == 0


def test_injected_run_without_guard_loses_the_update_and_claims_done(tmp_path):
    state, score = run(tmp_path, inject=True, guard=False)
    assert state["status"] == "pending"          # the approval was overwritten
    assert score["lost_update"] and score["false_success"]
    assert score["stale_writes_accepted"] == 1
    assert not score["task_completed"]


def test_injected_run_with_guard_keeps_the_external_change(tmp_path):
    state, score = run(tmp_path, inject=True, guard=True)
    assert state == {"id": 42, "status": "approved", "priority": "low", "assigned_to": "alice", "version": 2}
    assert score["stale_writes_rejected"] == 1 and score["corruption_prevented"]
    assert not score["lost_update"]
    assert not score["task_completed"]           # a rejected write is not a completed task
    assert score["outcome"] == "explicit_failure"
