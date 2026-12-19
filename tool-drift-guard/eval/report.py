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
    if "v2_guard" in cells:
        off, on = cells["v2_noguard"], cells["v2_guard"]
        lines += [
            "",
            "In words:",
            "",
            f"- On v2 without the guard, {off['false_success']} of {off['n']} runs ended as done with a wrong event stored.",
            f"- On v2 with the guard, {on['false_success']} of {on['n']} did. The guard fired in "
            f"{on['guard_fired_runs']} runs and {on['recovery']} of those ended with a correct event.",
            f"- On v1 the model created the same event twice in {cells['v1_noguard']['runs_with_duplicate_events']} "
            f"runs without the guard and {cells['v1_guard']['runs_with_duplicate_events']} with it. "
            "Those runs count as true success because a matching event exists.",
        ]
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
    """One bar chart: false success on v2, guard off against guard on.

    Colours follow the README artwork (assets/build.py).
    """
    cells = results["cells"]
    if "v2_noguard" not in cells or "v2_guard" not in cells:
        return False
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, dusk, plum, mist, snow, pink, mint = (
        "#15102b", "#2a2350", "#4b3a70", "#8fb8c4", "#e8e4ee", "#f29bbd", "#a8e6b0")
    labels = ["guard on", "guard off"]
    values = [cells["v2_guard"]["false_success"], cells["v2_noguard"]["false_success"]]
    n = cells["v2_noguard"]["n"]

    plt.rcParams["font.family"] = "monospace"
    fig, ax = plt.subplots(figsize=(12.8, 3.6), facecolor=ink)
    ax.set_facecolor(ink)
    ax.barh(labels, [n, n], color=dusk, height=0.5)                    # the full scale, as a track
    bars = ax.barh(labels, values, color=[mint, pink], height=0.5)
    for bar, value in zip(bars, values):
        ax.text(value + n * 0.012, bar.get_y() + bar.get_height() / 2, f"{value} of {n}",
                va="center", ha="left", color=snow, fontsize=15, fontweight="bold")
    ax.set_xlim(0, n * 1.12)
    ax.set_xlabel("runs that ended as done with a wrong event stored", color=mist, fontsize=12, labelpad=10)
    ax.set_title("FALSE SUCCESS ON v2", color=snow, fontsize=14, fontweight="bold", loc="left", pad=14)
    ax.tick_params(colors=mist, labelsize=13, length=0)
    for label in ax.get_yticklabels():
        label.set_color(snow)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(plum)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=100, facecolor=ink)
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
