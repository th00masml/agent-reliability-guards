"""Turn results.json into the bar chart and the generated README blocks.

    python -m eval.report

Every number in the README sits between generated markers and is written
here from results.json. Nothing in the README is typed by hand.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

CHART = "figures/false_success_v2.png"
ROWS = [
    ("v1_noguard", "v1, no guard"),
    ("v1_guard", "v1, guard"),
    ("v2_noguard", "v2, no guard"),
    ("v2_guard", "v2, guard"),
]


def results_block(results: dict[str, Any], chart: str | None) -> str:
    cells, checks = results["cells"], results["checks"]
    lines = [
        "| Cell | Tasks | True success | False success | Recovery | Extra tool calls per task |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for key, label in ROWS:
        if key in cells:
            c = cells[key]
            lines.append(
                f"| {label} | {c['n']} | {c['true_success']} | {c['false_success']} "
                f"| {c['recovery']} | {c['extra_tool_calls_per_task']} |"
            )
        else:
            lines.append(f"| {label} | not run | | | | |")
    lines.append("")
    lines += [
        "| Cell | Runs where the guard fired | Runs that left a wrong event behind | Runs with a duplicate event |",
        "| --- | --- | --- | --- |",
    ]
    for key, label in ROWS:
        if key in cells:
            c = cells[key]
            lines.append(
                f"| {label} | {c['guard_fired_runs']} | {c['runs_with_leftover_wrong_events']} "
                f"| {c['runs_with_duplicate_events']} |"
            )
    lines.append("")
    lines.append("Checks:")
    lines.append("")
    if "v1_noguard" in cells:
        verdict = "holds" if checks.get("v1_noguard_meets_threshold") else "FAILS"
        lines.append(
            f"- v1 without guard reaches the threshold: {verdict} "
            f"({cells['v1_noguard']['true_success']} of {cells['v1_noguard']['n']}, "
            f"threshold {checks['v1_noguard_threshold']})."
        )
        if not checks.get("v1_noguard_meets_threshold"):
            lines.append(
                "- The run stopped here. The model is too weak for the comparison to mean anything."
            )
    if "v1_guard" in cells:
        verdict = "holds" if checks.get("v1_guard_not_lower_than_v1_noguard") else "FAILS"
        lines.append(
            f"- v1 with guard does not score lower than v1 without: {verdict} "
            f"({cells['v1_guard']['true_success']} against {cells['v1_noguard']['true_success']})."
        )
    if chart:
        lines += ["", f"![False success on v2, guard off against guard on]({chart})"]
    return "\n".join(lines)


def setup_block(results: dict[str, Any]) -> str:
    m = results["meta"]
    return "\n".join([
        f"- Model: `{m['model']}`",
        f"- Tasks: {m['n_tasks']}, generated from seed {m['task_seed']}",
        f"- Temperature: {m['temperature']}",
        f"- Turn limit per run: {m['max_turns']}",
        f"- Tool schema: written from {m['tool_schema_version']}",
        f"- Drift: {m['drift']}",
    ])


def replace_block(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- {name}:start -->\n).*?(<!-- {name}:end -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"README is missing the {name} markers")
    return pattern.sub(lambda m: m.group(1) + body + "\n" + m.group(2), text)


def draw_chart(results: dict[str, Any], path: Path) -> bool:
    cells = results["cells"]
    if "v2_noguard" not in cells or "v2_guard" not in cells:
        return False
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = ["guard off", "guard on"]
    values = [cells["v2_noguard"]["false_success"], cells["v2_guard"]["false_success"]]
    n = cells["v2_noguard"]["n"]
    fig, ax = plt.subplots(figsize=(4.5, 3.6))
    bars = ax.bar(labels, values, color="#3b6ea5", width=0.55)
    ax.bar_label(bars, padding=3)
    ax.set_ylim(0, n * 1.1)
    ax.set_ylabel(f"false successes (of {n} tasks)")
    ax.set_title("False success on v2")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return True


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results.json")
    parser.add_argument("--readme", default="README.md")
    args = parser.parse_args(argv)

    results = json.loads(Path(args.results).read_text())
    has_chart = draw_chart(results, Path(CHART))
    readme = Path(args.readme)
    text = readme.read_text()
    text = replace_block(text, "results", results_block(results, CHART if has_chart else None))
    text = replace_block(text, "setup", setup_block(results))
    readme.write_text(text)
    print(f"updated {readme}" + (f" and {CHART}" if has_chart else ""))


if __name__ == "__main__":
    main()
