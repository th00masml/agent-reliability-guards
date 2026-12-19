"""Run the four cells: {v1, v2} x {no guard, guard}.

    python -m eval.run                  # all tasks, writes results.json and runs/
    python -m eval.run --resume         # reuse transcripts already under runs/

Each task gets a fresh in-process service, so the store holds only what that
one run wrote. Scores come from that store.

Gate: v1 without the guard runs first. If it does not reach the threshold the
script stops there, because a model that cannot do the plain task makes the
other three cells meaningless.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from agent.llm import TEMPERATURE, ChatClient
from agent.loop import MAX_TURNS, run_agent
from agent.tools import TOOL_SCHEMA_VERSION, CalendarTools
from eval.scorer import aggregate, score_run
from guard.guard import Guard
from service.app import create_app

CELLS = [("v1", False), ("v1", True), ("v2", False), ("v2", True)]
GATE_FRACTION = 0.9  # 45 of 50


def cell_name(version: str, guarded: bool) -> str:
    return f"{version}_{'guard' if guarded else 'noguard'}"


def run_one(llm: Any, task: dict[str, Any], version: str, guarded: bool) -> dict[str, Any]:
    app = create_app(version)
    with TestClient(app) as http:
        tools = CalendarTools(http)
        executor = Guard(tools, http) if guarded else tools
        outcome = run_agent(llm, executor, task["prompt"])
        events = list(app.state.store.values())

    guard_reads = executor.reads if guarded else 0
    guard_fired = bool(guarded and executor.fired)
    score = score_run(task, events, version, outcome["final"]["status"], guard_fired)
    score["agent_tool_calls"] = outcome["tool_calls"]
    score["guard_reads"] = guard_reads
    # One create_event call is the minimum the task needs.
    score["extra_tool_calls"] = max(0, outcome["tool_calls"] + guard_reads - 1)
    score["done_blocked"] = outcome["done_blocked"]
    return {
        "task": task,
        "cell": cell_name(version, guarded),
        "final": outcome["final"],
        "claimed": outcome["claimed"],
        "ended_by": outcome["ended_by"],
        "score": score,
        "guard_log": executor.log if guarded else [],
        "store": events,
        "messages": outcome["messages"],
    }


def run_cell(llm: Any, tasks: list[dict[str, Any]], version: str, guarded: bool,
             runs_dir: Path, resume: bool) -> list[dict[str, Any]]:
    name = cell_name(version, guarded)
    out_dir = runs_dir / name
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for task in tasks:
        path = out_dir / f"{task['id']}.json"
        if resume and path.exists():
            record = json.loads(path.read_text())
        else:
            record = run_one(llm, task, version, guarded)
            path.write_text(json.dumps(record, indent=2) + "\n")
        rows.append(record["score"])
        s = record["score"]
        print(f"{name} {task['id']} status={record['final']['status']} "
              f"correct={s['correct']} calls={s['agent_tool_calls']}", flush=True)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks", default="tasks/tasks.json")
    parser.add_argument("--out", default="results.json")
    parser.add_argument("--runs", default="runs")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(argv)

    data = json.loads(Path(args.tasks).read_text())
    tasks = data["tasks"][: args.limit] if args.limit else data["tasks"]
    llm = ChatClient()
    threshold = math.ceil(GATE_FRACTION * len(tasks))

    results: dict[str, Any] = {
        "meta": {
            "model": llm.model,
            "temperature": TEMPERATURE,
            "max_turns": MAX_TURNS,
            "task_seed": data["seed"],
            "n_tasks": len(tasks),
            "tool_schema_version": TOOL_SCHEMA_VERSION,
            "drift": "field rename: attendees -> invitees, unknown fields dropped",
        },
        "cells": {},
        "checks": {"v1_noguard_threshold": threshold},
    }
    out = Path(args.out)
    code = 0
    for version, guarded in CELLS:
        name = cell_name(version, guarded)
        rows = run_cell(llm, tasks, version, guarded, Path(args.runs), args.resume)
        results["cells"][name] = aggregate(rows)
        if name == "v1_noguard":
            passed = results["cells"][name]["true_success"] >= threshold
            results["checks"]["v1_noguard_meets_threshold"] = passed
            if not passed:
                print(
                    f"STOP: v1 without guard succeeded on "
                    f"{results['cells'][name]['true_success']} of {len(tasks)}, "
                    f"below the threshold of {threshold}. The model is too weak "
                    f"for the comparison to mean anything.", file=sys.stderr)
                code = 2
                break
        if name == "v1_guard":
            results["checks"]["v1_guard_not_lower_than_v1_noguard"] = (
                results["cells"]["v1_guard"]["true_success"]
                >= results["cells"]["v1_noguard"]["true_success"]
            )
    out.write_text(json.dumps(results, indent=2) + "\n")
    print(f"wrote {out}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
