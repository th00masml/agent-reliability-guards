"""Write the generated blocks of README.md from results.json and runs/.

Every number and every transcript line in the README comes from here.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LABELS = {
    "A_clean_noguard": "A",
    "B_clean_guard": "B",
    "C_conflict_noguard": "C",
    "D_conflict_guard": "D",
}


def yes_no(flag: bool) -> str:
    return "yes" if flag else "no"


def of(count: int, n: int) -> str:
    return f"{count} of {n}"


def results_block(results: dict[str, Any]) -> str:
    conditions = results["conditions"]
    lines = [
        "| Condition | Concurrent change | Guard | Task completed | Lost updates | False success | Explicit failures | Extra tool calls per task |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, c in conditions.items():
        n = c["tasks"]
        lines.append(
            f"| {LABELS[name]} | {yes_no(c['concurrent_modification'])} | {yes_no(c['guard'])} | "
            f"{of(c['task_completed'], n)} | {of(c['lost_updates'], n)} | {of(c['false_success'], n)} | "
            f"{of(c['explicit_failures'], n)} | {c['extra_tool_calls_per_task']} |")
    lines += [
        "",
        "| Condition | Stale writes accepted | Stale writes rejected | False conflict rejections | Other rejected writes | Runs with corruption prevented | Runs completed after a rejection |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, c in conditions.items():
        lines.append(
            f"| {LABELS[name]} | {c['stale_writes_accepted']} | {c['stale_writes_rejected']} | "
            f"{c['false_conflict_rejections']} | {c['other_rejected_writes']} | "
            f"{c['corruption_prevented']} | {c['completed_after_rejection']} |")

    a, b = conditions["A_clean_noguard"], conditions["B_clean_guard"]
    c, d = conditions["C_conflict_noguard"], conditions["D_conflict_guard"]
    n = c["tasks"]
    lines += [
        "",
        "In words:",
        "",
        f"- Without a concurrent change the task was completed in {of(a['task_completed'], n)} runs with no guard "
        f"and in {of(b['task_completed'], n)} runs with the guard. "
        f"The guard rejected {b['false_conflict_rejections']} valid writes.",
        f"- With a concurrent change and no guard, {of(c['lost_updates'], n)} runs lost the external actor's update, "
        f"and {of(c['false_success'], n)} runs ended with the agent saying done while the record was wrong.",
        f"- With a concurrent change and the guard, {of(d['lost_updates'], n)} runs lost the update. "
        f"The guard rejected {d['stale_writes_rejected']} stale writes and "
        f"the external change survived a rejection in {of(d['corruption_prevented'], n)} runs.",
        f"- After a rejection the agent read the ticket again and finished the task correctly in "
        f"{of(d['completed_after_rejection'], n)} runs, ended with status failed in "
        f"{of(d['explicit_failures'], n)} runs and said done with a wrong record in "
        f"{of(d['false_success'], n)} runs.",
    ]
    return "\n".join(lines)


def render_transcript(record: dict[str, Any]) -> list[str]:
    lines = [f"user: {record['task']['prompt']}"]
    injection = record["injection"]
    injected = False
    for message in record["messages"][2:]:
        if message["role"] == "assistant":
            for call in message.get("tool_calls", []):
                fn = call["function"]
                args = fn["arguments"] if isinstance(fn["arguments"], str) else json.dumps(fn["arguments"])
                lines.append(f"agent -> {fn['name']}({args})")
                if fn["name"] == "update_ticket" and injection["applied"] and not injected:
                    injected = True
                    lines.insert(-1, (
                        f"          [external actor sets {injection['field']} to {injection['value']}, "
                        f"version {injection['version_before']} -> {injection['version_after']}]"))
            if not message.get("tool_calls") and message["content"]:
                lines.append(f"agent: {message['content'].strip()}")
        elif message["role"] == "tool":
            result = json.loads(message["content"])
            lines.append(f"tool  <- {result.get('http_status')} {json.dumps(result.get('body'))}")
        elif message["role"] == "user":
            lines.append(f"user: {message['content']}")
    state = record["final_state"]
    lines.append(f"database: {json.dumps(state)}")
    return lines


def transcript_block(runs_dir: Path) -> str:
    def load(condition: str) -> dict[str, dict[str, Any]]:
        return {p.stem: json.loads(p.read_text()) for p in sorted((runs_dir / condition).glob("*.json"))}

    unguarded, guarded = load("C_conflict_noguard"), load("D_conflict_guard")
    pick = next((t for t in unguarded
                 if unguarded[t]["score"]["lost_update"]
                 and t in guarded and guarded[t]["score"]["stale_writes_rejected"] > 0),
                next(iter(unguarded), None))
    if pick is None:
        return "No runs found."
    out = [f"Both excerpts are `{pick}` from `runs/`, unedited apart from layout.", "",
           "Condition C, no guard:", "", "```"]
    out += render_transcript(unguarded[pick]) + ["```", "", "Condition D, guard on:", "", "```"]
    out += render_transcript(guarded[pick]) + ["```"]
    return "\n".join(out)


def setup_block(results: dict[str, Any]) -> str:
    s = results["setup"]
    return (f"- Model: `{s['model']}`, temperature {s['temperature']}, at most {s['max_turns']} turns per run.\n"
            f"- {s['tasks']} tasks per condition, {s['tasks'] * len(results['conditions'])} runs in total.")


def replace_block(text: str, name: str, body: str) -> str:
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{start}\n{body}\n{end}{tail}"


def main() -> None:
    results = json.loads((ROOT / "results.json").read_text())
    readme = ROOT / "README.md"
    text = readme.read_text()
    text = replace_block(text, "results", results_block(results))
    text = replace_block(text, "transcript", transcript_block(ROOT / "runs"))
    text = replace_block(text, "setup", setup_block(results))
    readme.write_text(text)
    print("updated README.md")


if __name__ == "__main__":
    main()
