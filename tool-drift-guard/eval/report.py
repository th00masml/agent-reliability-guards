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

CHART = "figures/false_success.png"
LABELS = {
    "v1": "v1, unchanged",
    "v2": "v2, field renamed",
    "v3": "v3, type changed",
    "v4": "v4, default changed",
    "v5": "v5, meaning changed",
}
# The forecasts from the README's "Predictions" section: does the guard fire?
PREDICTED_TO_FIRE = {"v1": False, "v2": True, "v3": True, "v4": False, "v5": True}


def runs(k: int, n: int) -> str:
    """Counts in words where the count is all or nothing. One model at temperature 0
    repeats one behaviour, so "every run" says more than a rate would."""
    if k == n:
        return "every run"
    if k == 0:
        return "no run"
    return f"{k} of {n} runs"


def versions_in(cells: dict[str, Any]) -> list[str]:
    return [v for v in LABELS if f"{v}_noguard" in cells or f"{v}_guard" in cells]


def results_block(results: dict[str, Any], chart: str | None) -> str:
    cells, checks = results["cells"], results["checks"]
    versions = versions_in(cells)
    pairs = [(v, g) for v in versions for g in ("noguard", "guard") if f"{v}_{g}" in cells]
    lines = [
        "| API version | Guard | Tasks | True success | False success | Guard fired | Recovery | Extra tool calls per task |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for v, g in pairs:
        c = cells[f"{v}_{g}"]
        lines.append(
            f"| {LABELS[v]} | {'on' if g == 'guard' else 'off'} | {c['n']} | {c['true_success']} "
            f"| {c['false_success']} | {c['guard_fired_runs']} | {c['recovery']} | {c['extra_tool_calls_per_task']} |"
        )
    lines += [
        "",
        "| API version | Guard | Wrong state, guard silent | False alarms | Runs that left a wrong event behind | Runs with a duplicate event |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for v, g in pairs:
        c = cells[f"{v}_{g}"]
        silent = c["runs_with_wrong_state_and_silent_guard"] if g == "guard" else "n/a"
        alarms = c["runs_with_false_alarm"] if g == "guard" else "n/a"
        lines.append(
            f"| {LABELS[v]} | {'on' if g == 'guard' else 'off'} | {silent} | {alarms} "
            f"| {c['runs_with_leftover_wrong_events']} | {c['runs_with_duplicate_events']} |"
        )

    guarded = [v for v in versions if f"{v}_guard" in cells]
    if guarded:
        lines += [
            "",
            "Predictions against results:",
            "",
            "| API version | Predicted | Guard fired | Prediction |",
            "| --- | --- | --- | --- |",
        ]
        for v in guarded:
            c = cells[f"{v}_guard"]
            fired, n = c["guard_fired_runs"], c["n"]
            held = fired == (n if PREDICTED_TO_FIRE[v] else 0)
            lines.append(
                f"| {LABELS[v]} | {'fires in every run' if PREDICTED_TO_FIRE[v] else 'fires in no run'} "
                f"| in {runs(fired, n)} | {'held' if held else 'DID NOT HOLD'} |"
            )

    lines += ["", "Checks:", ""]
    if "v1_noguard" in cells:
        base = cells["v1_noguard"]
        verdict = "holds" if checks.get("v1_noguard_meets_threshold") else "FAILS"
        lines.append(
            f"- The model can do the plain task: {verdict}. On v1 without the guard the requested event was "
            f"stored in {base['runs_with_matching_event']} of {base['n']} runs, threshold "
            f"{checks['v1_noguard_threshold']}."
        )
        if not checks.get("v1_noguard_meets_threshold"):
            lines.append(
                "- The run stopped here. The model is too weak for the comparison to mean anything."
            )
        lines.append(
            f"- Strict success on v1 without the guard, where a duplicate fails the run: "
            f"{base['true_success']} of {base['n']}."
        )
    if "v1_guard" in cells:
        verdict = "holds" if checks.get("v1_guard_not_lower_than_v1_noguard") else "FAILS"
        lines.append(
            f"- v1 with guard does not score lower than v1 without: {verdict} "
            f"({cells['v1_guard']['true_success']} against {cells['v1_noguard']['true_success']})."
        )
        lines.append(
            f"- False alarms on the unchanged API: the guard objected to a correct event in "
            f"{runs(cells['v1_guard']['runs_with_false_alarm'], cells['v1_guard']['n'])}."
        )

    words = []
    for v in versions:
        if v == "v1" or f"{v}_noguard" not in cells or f"{v}_guard" not in cells:
            continue
        off, on = cells[f"{v}_noguard"], cells[f"{v}_guard"]
        words.append(
            f"- {LABELS[v]}: without the guard, {runs(off['false_success'], off['n'])} ended as done with a "
            f"wrong calendar. With the guard, {runs(on['false_success'], on['n'])} did. The guard fired in "
            f"{runs(on['guard_fired_runs'], on['n'])}, and {runs(on['recovery'], on['n'])} went on to a correct state. "
            f"A wrong event was left behind in {runs(on['runs_with_leftover_wrong_events'], on['n'])}."
        )
    if "v1_guard" in cells:
        off, on = cells["v1_noguard"], cells["v1_guard"]
        words.append(
            f"- v1, unchanged: the model created the same event twice in {off['runs_with_duplicate_events']} of "
            f"{off['n']} runs without the guard and {on['runs_with_duplicate_events']} of {on['n']} with it, and "
            f"reported done each time. The guard stayed silent in all of them: each of the two events matches "
            f"the call that created it, and no postcondition looks at the calendar as a whole."
        )
    if words:
        lines += ["", "In words:", ""] + words
    if chart:
        lines += ["", f"![False success per API version, guard off against guard on]({chart})"]
    return "\n".join(lines)


def summary_block(results: dict[str, Any]) -> str:
    """The short version for the top of the README: what the runs show and what the guard cannot do."""
    cells = results["cells"]
    changed = [v for v in versions_in(cells)
               if v != "v1" and f"{v}_noguard" in cells and f"{v}_guard" in cells]
    if not changed:
        return "The run stopped before the changed API versions were measured. See the results below."
    short = {"v2": "the renamed field", "v3": "the changed type", "v4": "the changed default",
             "v5": "the changed meaning of the start time"}
    names = lambda vs: ", ".join(f"{short[v]} (`{v}`)" for v in vs)
    n = cells[f"{changed[0]}_noguard"]["n"]
    silent = [v for v in changed if cells[f"{v}_noguard"]["false_success"] == cells[f"{v}_noguard"]["n"]]
    caught = [v for v in changed if cells[f"{v}_guard"]["guard_fired_runs"] == cells[f"{v}_guard"]["n"]]
    missed = [v for v in changed if cells[f"{v}_guard"]["guard_fired_runs"] == 0]
    total = sum(cells[f"{v}_guard"]["n"] for v in changed)
    recovered = sum(cells[f"{v}_guard"]["recovery"] for v in changed)
    leftover = sum(cells[f"{v}_guard"]["runs_with_leftover_wrong_events"] for v in changed)
    model = results["meta"]["model"]
    lines = [f"**Results.** Model `{model}`, temperature {results['meta']['temperature']}, {n} tasks per cell, "
             f"{len(changed)} silent API changes, each run with the guard off and on.", ""]
    if silent:
        lines.append(f"- Guard off: the agent reported done with a wrong calendar in every run, for "
                     f"{names(silent)}.")
    for v in changed:
        if v not in silent:
            c = cells[f"{v}_noguard"]
            lines.append(f"- Guard off: on `{v}` the agent reported done with a wrong calendar in "
                         f"{runs(c['false_success'], c['n'])}.")
    if caught:
        clean = all(cells[f"{v}_guard"]["false_success"] == 0 for v in caught)
        lines.append(f"- Guard on: the guard fired in every run for {names(caught)}"
                     + (", and no run there ended as done with a wrong calendar." if clean else "."))
    for v in changed:
        if v not in caught and v not in missed:
            c = cells[f"{v}_guard"]
            lines.append(f"- Guard on: on `{v}` the guard fired in {runs(c['guard_fired_runs'], c['n'])}.")
    base = cells.get("v1_guard")
    if base is not None:
        lines.append(f"- On the unchanged API the guard raised a false alarm in {runs(base['runs_with_false_alarm'], base['n'])}.")
    plain = cells.get("v1_noguard")
    if base is not None and plain is not None and base["runs_with_duplicate_events"]:
        dup, bn = base["runs_with_duplicate_events"], base["n"]
        only_dups = (base["false_success"] == dup
                     and plain["false_success"] == plain["runs_with_duplicate_events"] == dup)
        lines += ["", "**The false successes on the unchanged API are a model error, not drift.** "
                  + (f"The tables below show {dup} of {bn} false successes on the unchanged API, with the guard "
                     f"off and on. Every one of them is a run where the model created the same event twice and "
                     f"reported done. " if only_dups else
                     f"On the unchanged API the model created the same event twice in {runs(dup, bn)} with the "
                     f"guard on and reported done. ")
                  + "The service did what it was asked both times, so each stored event matches the call that "
                    "created it and no postcondition fails. That is why the guard is silent there: a duplicate is "
                    "outside what a postcondition on one call can see. Which runs have a duplicate depends on the "
                    "model. Everything in the rows for the changed API versions depends on the service."]
    lines += ["", "**What the guard cannot do.**", ""]
    if missed:
        lines.append(f"- It missed {names(missed)} in every run. There the stored event is exactly what the call "
                     f"asked for, so a check written from the call has nothing to compare.")
    lines.append(f"- It does not repair. Of the {total} guarded runs on a changed API, {recovered} went on to a "
                 f"correct state, and {leftover} left the wrong event in the service.")
    if base is not None and base["runs_with_duplicate_events"]:
        lines.append("- It checks one call at a time and never looks at the calendar as a whole, so it does not "
                     "see the duplicates described above.")
    return "\n".join(lines)


def setup_block(results: dict[str, Any]) -> str:
    m = results["meta"]
    lines = [
        f"- Model: `{m['model']}`",
        f"- Tasks: {m['n_tasks']}, generated from seed {m['task_seed']}",
        f"- Temperature: {m['temperature']}",
        f"- Turn limit per run: {m['max_turns']}",
        f"- Tool schema: written from {m['tool_schema_version']}",
        "- API versions:",
    ]
    lines += [f"  - `{v}`: {text}" for v, text in m["versions"].items()]
    return "\n".join(lines)


def replace_block(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- {name}:start -->\n).*?(<!-- {name}:end -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"README is missing the {name} markers")
    return pattern.sub(lambda m: m.group(1) + body + "\n" + m.group(2), text)


def draw_chart(results: dict[str, Any], path: Path) -> bool:
    """One bar chart: false success per changed API version, guard off against guard on.

    Colours follow the README artwork (assets/build.py).
    """
    cells = results["cells"]
    versions = [v for v in versions_in(cells)
                if v != "v1" and f"{v}_noguard" in cells and f"{v}_guard" in cells]
    if not versions:
        return False
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ink, dusk, plum, mist, snow, pink, pale = (
        "#15102b", "#2a2350", "#4b3a70", "#8fb8c4", "#e8e4ee", "#f29bbd", "#f7c9da")
    n = cells[f"{versions[0]}_noguard"]["n"]
    labels, values, colours = [], [], []
    for v in reversed(versions):           # barh draws bottom up
        for g, colour in (("guard", pale), ("noguard", pink)):   # a false success is bad in both, so no green
            labels.append(f"{LABELS[v]}  |  guard {'on' if g == 'guard' else 'off'}")
            values.append(cells[f"{v}_{g}"]["false_success"])
            colours.append(colour)

    plt.rcParams["font.family"] = "monospace"
    fig, ax = plt.subplots(figsize=(12.8, 1.1 + 0.62 * len(labels)), facecolor=ink)
    ax.set_facecolor(ink)
    ax.barh(labels, [n] * len(labels), color=dusk, height=0.6)       # the full scale, as a track
    bars = ax.barh(labels, values, color=colours, height=0.6)
    for bar, value in zip(bars, values):
        ax.text(value + n * 0.012, bar.get_y() + bar.get_height() / 2, f"{value} of {n}",
                va="center", ha="left", color=snow, fontsize=13, fontweight="bold")
    ax.set_xlim(0, n * 1.12)
    ax.set_xlabel("runs that ended as done with a wrong calendar", color=mist, fontsize=12, labelpad=10)
    ax.set_title("FALSE SUCCESS PER API VERSION", color=snow, fontsize=14, fontweight="bold", loc="left", pad=14)
    ax.tick_params(colors=mist, labelsize=12, length=0)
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
    text = replace_block(text, "summary", summary_block(results))
    readme.write_text(text)
    print(f"updated {readme}" + (f" and {CHART}" if has_chart else ""))


if __name__ == "__main__":
    main()
