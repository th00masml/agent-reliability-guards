"""Fill the generated tables of the top-level README from the two results.json files."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def of(count: int, n: int) -> str:
    return f"{count} of {n}"


def drift_block() -> str:
    r = json.loads((ROOT / "tool-drift-guard" / "results.json").read_text())
    labels = {"v1_noguard": ("v1, schema matches", "no"), "v1_guard": ("v1, schema matches", "yes"),
              "v2_noguard": ("v2, field renamed", "no"), "v2_guard": ("v2, field renamed", "yes")}
    lines = [f"Model `{r['meta']['model']}`, temperature {r['meta']['temperature']}, "
             f"{r['meta']['n_tasks']} tasks per cell.", "",
             "| Service | Guard | True success | False success | Guard fired | Recovery | Wrong event left behind |",
             "|---|---|---|---|---|---|---|"]
    for name, (service, guard) in labels.items():
        c = r["cells"].get(name)
        if c is None:      # a run that stopped at the baseline check has fewer cells
            continue
        n = c["n"]
        lines.append(f"| {service} | {guard} | {of(c['true_success'], n)} | {of(c['false_success'], n)} | "
                     f"{of(c['guard_fired_runs'], n)} | {of(c['recovery'], n)} | "
                     f"{of(c['runs_with_leftover_wrong_events'], n)} |")
    g = r["cells"].get("v2_guard")
    if g is None:
        lines += ["", "The run stopped before all four cells were measured, so only the cells above are reported."]
        return "\n".join(lines)
    lines += ["", f"After the rename the guard fired in {of(g['guard_fired_runs'], g['n'])} runs and "
                  f"{of(g['false_success'], g['n'])} runs ended as a false success. "
                  f"{of(g['recovery'], g['n'])} runs recovered, and the wrong event stayed in the service in "
                  f"{of(g['runs_with_leftover_wrong_events'], g['n'])}. The guard turns a silent failure into a "
                  f"reported one. It does not repair the call and it does not clean up."]
    return "\n".join(lines)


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


def replace_block(text: str, name: str, body: str) -> str:
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    return f"{head}{start}\n{body}\n{end}{tail}"


def main() -> None:
    readme = ROOT / "README.md"
    text = readme.read_text()
    text = replace_block(text, "drift", drift_block())
    text = replace_block(text, "stale", stale_block())
    readme.write_text(text)
    print("updated README.md")


if __name__ == "__main__":
    main()
