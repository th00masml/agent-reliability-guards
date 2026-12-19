"""Fill the generated tables of the top-level README from the two results.json files."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def of(count: int, n: int) -> str:
    return f"{count} of {n}"


def drift_block() -> str:
    r = json.loads((ROOT / "tool-drift-guard" / "results.json").read_text())
    services = {"v1": "v1, schema matches", "v2": "v2, field renamed", "v3": "v3, type changed",
                "v4": "v4, default changed", "v5": "v5, meaning changed"}
    cells = r["cells"]
    lines = [f"Model `{r['meta']['model']}`, temperature {r['meta']['temperature']}, "
             f"{r['meta']['n_tasks']} tasks per cell.", "",
             "| Service | Guard | True success | False success | Guard fired | Recovery | Wrong event left behind |",
             "|---|---|---|---|---|---|---|"]
    for version, service in services.items():
        for key, guard in ((f"{version}_noguard", "no"), (f"{version}_guard", "yes")):
            c = cells.get(key)
            if c is None:      # a run that stopped at the baseline check has fewer cells
                continue
            n = c["n"]
            lines.append(f"| {service} | {guard} | {of(c['true_success'], n)} | {of(c['false_success'], n)} | "
                         f"{of(c['guard_fired_runs'], n)} | {of(c['recovery'], n)} | "
                         f"{of(c['runs_with_leftover_wrong_events'], n)} |")
    changed = [v for v in services if v != "v1" and f"{v}_guard" in cells]
    if not changed:
        lines += ["", "The run stopped before the changed API versions were measured, so only the cells above are reported."]
        return "\n".join(lines)
    caught = [v for v in changed if cells[f"{v}_guard"]["guard_fired_runs"] == cells[f"{v}_guard"]["n"]]
    missed = [v for v in changed if cells[f"{v}_guard"]["guard_fired_runs"] == 0]
    mixed = [v for v in changed if v not in caught and v not in missed]
    recovered = sum(cells[f"{v}_guard"]["recovery"] for v in changed)
    total = sum(cells[f"{v}_guard"]["n"] for v in changed)
    names = lambda vs: ", ".join(f"`{v}`" for v in vs)
    parts = []
    if caught:
        parts.append(f"The guard fired in every run on {names(caught)}.")
    if missed:
        parts.append(f"It fired in no run on {names(missed)}, where the stored event is exactly what the call asked for.")
    if mixed:
        parts.append(f"It fired in some runs on {names(mixed)}.")
    base = cells.get("v1_guard")
    if base is not None:
        parts.append(f"On the unchanged API it raised a false alarm in {of(base['runs_with_false_alarm'], base['n'])} runs.")
    parts.append(f"{of(recovered, total)} runs with a changed API went on to a correct state. The guard turns a silent "
                 f"failure into a reported one where the change touches something the call stated. It does not repair "
                 f"the call and it does not clean up.")
    lines += ["", " ".join(parts)]
    note = baseline_note(cells)
    if note:
        lines += ["", note]
    return "\n".join(lines)


def baseline_note(cells: dict) -> str:
    """Why the unchanged API shows false successes at all: the model, not the service."""
    base, plain = cells.get("v1_guard"), cells.get("v1_noguard")
    if base is None or plain is None or not base["runs_with_duplicate_events"]:
        return ""
    dup, n = base["runs_with_duplicate_events"], base["n"]
    if not (base["false_success"] == dup and plain["false_success"] == plain["runs_with_duplicate_events"] == dup):
        return (f"On the unchanged API the model created the same event twice in {of(dup, n)} guarded runs and "
                f"reported done. That is a model error and outside what a postcondition on one call can see.")
    return (f"The {of(dup, n)} false successes in the `v1` rows are a model error, not drift. In each of those runs "
            f"the model created the same event twice and reported done. The service stored both events as asked, "
            f"so no postcondition fails and the guard is silent. The count is the same with and without it. A "
            f"duplicate is outside what a postcondition on one call can see. Those rows depend on the model. The "
            f"rows for the changed API versions depend on the service.")


def stale_block() -> str:
    r = json.loads((ROOT / "agent-stale-write-guard" / "results.json").read_text())
    s = r["setup"]
    lines = [f"Model `{s['model']}`, {s['quantization']}, temperature {s['temperature']}, "
             f"{s['tasks']} tasks per condition.", "",
             "| Concurrent change | Guard | Success | Lost updates | False success | Stale writes rejected | Valid writes rejected |",
             "|---|---|---|---|---|---|---|"]
    for c in r["conditions"].values():
        n = c["tasks"]
        lines.append(f"| {'yes' if c['concurrent_modification'] else 'no'} | {'yes' if c['guard'] else 'no'} | "
                     f"{of(c['success'], n)} | {of(c['lost_updates'], n)} | {of(c['false_success'], n)} | "
                     f"{c['stale_writes_rejected']} | {c['false_conflict_rejections']} |")
    d = r["conditions"]["D_conflict_guard"]
    n = d["tasks"]
    lines += ["", f"With the guard {of(d['lost_updates'], n)} runs lost the external change. After a rejection the "
                  f"agent read the ticket again in {of(d['reread_after_rejection'], n)} runs and ended with status "
                  f"failed in {of(d['explicit_failures'], n)}. The guard rejects the unsafe write. It does not "
                  f"finish the task. The successes it shows are runs where leaving the ticket alone was the right "
                  f"outcome."]
    return "\n".join(lines)


def short_block() -> str:
    """The top of the README: one paragraph per demo with its result and its limit."""
    d = json.loads((ROOT / "tool-drift-guard" / "results.json").read_text())["cells"]
    changed = [v for v in ("v2", "v3", "v4", "v5") if f"{v}_guard" in d and f"{v}_noguard" in d]
    lines = []
    if changed:
        n = sum(d[f"{v}_noguard"]["n"] for v in changed)
        off = sum(d[f"{v}_noguard"]["false_success"] for v in changed)
        on = sum(d[f"{v}_guard"]["false_success"] for v in changed)
        caught = [v for v in changed if d[f"{v}_guard"]["guard_fired_runs"] == d[f"{v}_guard"]["n"]]
        missed = [v for v in changed if d[f"{v}_guard"]["guard_fired_runs"] == 0]
        fixed = sum(d[f"{v}_guard"]["recovery"] for v in changed)
        lines.append(f"- **tool-drift-guard.** {len(changed)} silent API changes. Without the guard the agent reported "
                     f"success on a wrong calendar in {of(off, n)} runs, with the guard in {of(on, n)}. The guard "
                     f"caught {len(caught)} of the {len(changed)} changes in every run and missed {len(missed)} in "
                     f"every run, a changed default that no check written from the call can see. It repaired "
                     f"nothing: {of(fixed, n)} guarded runs reached a correct state.")
        note = baseline_note(d)
        if note:
            lines.append("- **Reading the baseline row of that demo.** " + note)
    s = json.loads((ROOT / "agent-stale-write-guard" / "results.json").read_text())["conditions"]
    c, g = s["C_conflict_noguard"], s["D_conflict_guard"]
    lines.append(f"- **agent-stale-write-guard.** A ticket changes between the agent's read and its write. Without "
                 f"the guard {of(c['lost_updates'], c['tasks'])} runs overwrote the other change and reported "
                 f"success, with the guard {of(g['lost_updates'], g['tasks'])}. The guard rejects the stale write "
                 f"and stops there. It does not finish the task: the agent ended "
                 f"{of(g['explicit_failures'], g['tasks'])} of those runs with status failed.")
    return "\n".join(lines)


def replace_block(text: str, name: str, body: str) -> str:
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{start}\n{body}\n{end}{tail}"


def main() -> None:
    readme = ROOT / "README.md"
    text = readme.read_text()
    text = replace_block(text, "short", short_block())
    text = replace_block(text, "drift", drift_block())
    text = replace_block(text, "stale", stale_block())
    readme.write_text(text)
    print("updated README.md")


if __name__ == "__main__":
    main()
