"""Run the four conditions and write results.json and runs/.

  A_clean_noguard     no concurrent modification, no guard
  B_clean_guard       no concurrent modification, guard on
  C_conflict_noguard  concurrent modification, no guard
  D_conflict_guard    concurrent modification, guard on

The concurrent modification is injected by a hook in the tool executor. It
fires when the agent issues its first update_ticket call, before that write
reaches the service. So it always lands after the agent's read and before
its write, with no timing involved. The model is told nothing about it.

LLM_QUANTIZATION and LLM_SERVER are free-text labels copied into
results.json so the table names what produced it.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from agent.llm import ChatClient, TEMPERATURE
from agent.loop import MAX_TURNS, run_agent
from agent.tools import TicketTools
from eval.scorer import FIELDS, aggregate, score_run
from service.app import create_app
from service.store import TicketStore

ROOT = Path(__file__).resolve().parent.parent
CONDITIONS = [
    ("A_clean_noguard", False, False),
    ("B_clean_guard", False, True),
    ("C_conflict_noguard", True, False),
    ("D_conflict_guard", True, True),
]


def external_actor(store: TicketStore, task: dict[str, Any], log: dict[str, Any]):
    """Return the hook that applies the external change with its own valid version."""
    def act() -> None:
        current = store.get(task["ticket_id"])
        record = {f: current[f] for f in FIELDS}
        change = task["external_change"]
        record[change["field"]] = change["value"]
        applied = store.write_if_version(task["ticket_id"], **record, expected_version=current["version"])
        log.update({"applied": applied, "kind": change["kind"],
                    "field": change["field"], "value": change["value"],
                    "version_before": current["version"], "version_after": current["version"] + 1})
    return act


def reread_after_rejection(record: dict[str, Any]) -> bool:
    """True if the agent read the ticket again after a write was rejected."""
    rejected = False
    for message in record["messages"]:
        if message["role"] == "tool" and json.loads(message["content"]).get("http_status") in (409, 428):
            rejected = True
        elif rejected and any(c["function"]["name"] == "get_ticket" for c in message.get("tool_calls", [])):
            return True
    return False


def run_one(llm: Any, task: dict[str, Any], inject: bool, guard: bool, workdir: str) -> dict[str, Any]:
    store = TicketStore(str(Path(workdir) / f"{task['task_id']}_{int(inject)}{int(guard)}.sqlite"))
    store.insert(task["ticket_id"], **task["initial"])
    injection: dict[str, Any] = {"applied": False}
    with TestClient(create_app(store, guard)) as http:
        tools = TicketTools(http, store, guard,
                            before_first_write=external_actor(store, task, injection) if inject else None)
        result = run_agent(llm, tools, task["prompt"])
    final_state = store.get(task["ticket_id"])
    score = score_run(task, final_state, injection["applied"], result["final"]["status"],
                      tools.writes, result["tool_calls"])
    return {
        "task": task, "inject": inject, "guard": guard, "injection": injection,
        "final_state": final_state, "final": result["final"], "ended_by": result["ended_by"],
        "tool_calls": result["tool_calls"], "writes": tools.writes, "score": score,
        "messages": result["messages"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--out", default=str(ROOT / "results.json"))
    parser.add_argument("--runs", default=str(ROOT / "runs"))
    args = parser.parse_args()

    tasks = json.loads((ROOT / "tasks" / "tasks.json").read_text())[: args.limit]
    llm = ChatClient()
    runs_dir = Path(args.runs)
    conditions: dict[str, Any] = {}

    with tempfile.TemporaryDirectory() as workdir:
        for name, inject, guard in CONDITIONS:
            rows = []
            for task in tasks:
                path = runs_dir / name / f"{task['task_id']}.json"
                if args.resume and path.exists():
                    record = json.loads(path.read_text())
                else:
                    record = run_one(llm, task, inject, guard, workdir)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(record, indent=2) + "\n")
                rows.append({**record["score"], "reread_after_rejection": reread_after_rejection(record)})
                print(f"{name} {task['task_id']} {record['score']['outcome']}", flush=True)
            conditions[name] = {"concurrent_modification": inject, "guard": guard, **aggregate(rows)}

    results = {
        "setup": {
            "model": llm.model,
            "quantization": os.environ.get("LLM_QUANTIZATION", "not stated"),
            "endpoint": llm.base_url,
            "server": os.environ.get("LLM_SERVER", "not stated"),
            "temperature": TEMPERATURE, "max_turns": MAX_TURNS, "tasks": len(tasks),
        },
        "conditions": conditions,
    }
    Path(args.out).write_text(json.dumps(results, indent=2) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
