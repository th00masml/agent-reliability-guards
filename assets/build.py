"""Draws the artwork for the top-level README and the extra figures of both demos.

    python assets/build.py

It reuses the palette, grid, frame and timeline of tool-drift-guard/assets/build.py,
so every picture in the repository reads as one set. The figures carry no
measured numbers. Those live in the generated README tables.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tool-drift-guard" / "assets"))

import build as kit  # noqa: E402
from build import (AQUA, DUSK, INK, MINT, MIST, PEACH, PINK, PLUM, ROSE, SNOW, W,  # noqa: E402
                   Timeline, box, dotted, frame, marching, text)

DARK = "#0c0919"


# ---------- shared pieces ----------

def ribbon(t, y, s, col, start, w=816):
    x = (W - w) // 2
    return (f'<g opacity="0">{t.show(start)}<rect x="{x}" y="{y}" width="{w}" height="48" fill="{col}"/>'
            + text(W // 2, y + 31, s, INK, 19, bold=True, spacing=1) + "</g>")


def card(t, x, y, w, title, rows, col, row_h=36):
    """A record card. Each row is (key, [(value, colour, start, end), ...])."""
    h = 44 + row_h * len(rows) + 12
    o = [f'<rect x="{x + 8}" y="{y + 8}" width="{w}" height="{h}" fill="{DARK}"/>',
         f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{DUSK}" stroke="{col}" stroke-width="8"/>',
         f'<rect x="{x}" y="{y}" width="{w}" height="36" fill="{col}"/>',
         text(x + w // 2, y + 25, title, INK, 16, bold=True, spacing=3)]
    for i, (key, variants) in enumerate(rows):
        ry = y + 44 + row_h * i + 26
        o.append(text(x + 20, ry, key, MIST, 15, "start"))
        for value, vcol, start, end in variants:
            o.append(f'<text x="{x + w - 20}" y="{ry}" {kit.MONO} font-size="17" font-weight="700" '
                     f'text-anchor="end" fill="{vcol}" opacity="0">{t.show(start, end)}{value}</text>')
    return "".join(o), h


def flash(t, x, y, w, h, col, start, end):
    return (f'<rect x="{x - 8}" y="{y - 8}" width="{w + 16}" height="{h + 16}" fill="none" stroke="{col}" '
            f'stroke-width="8" opacity="0">{t.show(start, end)}</rect>')


def step_row(o, y, items, arrow_col=MIST, bw=264, bh=88):
    """A row of boxes joined by marching arrows. items: (name, sub, colour)."""
    gap = (W - 80 - bw * len(items)) // (len(items) - 1)
    xs = [40 + (bw + gap) * i for i in range(len(items))]
    for x, (name, sub, col) in zip(xs, items):
        o.append(box(x, y, bw, bh, name, sub, col, 17))
    for a, b in zip(xs, xs[1:]):
        o.append(marching((a + bw + 12, y + bh // 2), (b - 12, y + bh // 2), arrow_col, step=8))
    return xs


# ---------- top level ----------

def banner() -> str:
    return kit.scene(["AGENT RELIABILITY", "GUARDS"], "信じるな、確かめろ",
                     "TWO SILENT AGENT FAILURES, REPRODUCED AND GUARDED", "agent-reliability-guards")


def overview() -> str:
    H, t = 568, Timeline(14)
    o = frame(H, "WHERE THE GUARDS SIT", "概要",
              "The agent's tool calls pass through a guard to the service. The scorer reads the stored state "
              "and does not trust the agent's final answer.", 21)
    bw, by, bh = 208, 112, 104
    xs = [56, 376, 696, 1016]
    mid = by + bh // 2
    for a, b in zip(xs, xs[1:]):
        o.append(dotted((a + bw + 16, mid), (b - 16, mid)))
    o.append(box(xs[0], by, bw, bh, "AGENT", "エージェント", AQUA) + box(xs[1], by, bw, bh, "GUARD", "ツール境界", MINT)
             + box(xs[2], by, bw, bh, "SERVICE", "サービス", PINK) + box(xs[3], by, bw, bh, "STATE", "実際の状態", PEACH))
    o.append(text(xs[1] + bw // 2, by - 20, "at the tool boundary", MINT, 15))
    o.append(text(xs[3] + bw // 2, by - 20, "the source of truth", PEACH, 15))
    right = lambda i: xs[i] + bw + 24
    left = lambda i: xs[i] - 8
    o.append(t.pill("tool call", AQUA, 0.3, 1.5, (right(0), mid - 24), (left(1), mid - 24)))
    o.append(t.pill("tool call", AQUA, 1.7, 2.9, (right(1), mid - 24), (left(2), mid - 24)))
    o.append(t.pill("write", PINK, 3.1, 4.1, (right(2), mid - 24), (left(3), mid - 24)))
    o.append(t.pill("200 OK", MINT, 4.4, 5.6, (left(2), mid + 24), (right(1), mid + 24)))
    o.append(t.note(xs[1] + bw // 2, by + bh + 36, "checks the state, not the status", MINT, 5.8, 9.4))
    o.append(t.pill("error", PINK, 7.0, 8.2, (left(1), mid + 24), (right(0), mid + 24)))
    # the two guards
    gy = 312
    o.append(box(216, gy, 400, 88, "READ AFTER WRITE", "tool-drift-guard", MINT, 18)
             + box(664, gy, 400, 88, "VERSION CHECK ON WRITE", "agent-stale-write-guard", MINT, 18))
    o.append(dotted((xs[1] + bw // 2, by + bh + 56), (xs[1] + bw // 2, gy - 16), MINT, 16))
    o.append(text(640, gy - 14, "one guard per demo", MINT, 15))
    # the scorer
    o.append(marching((xs[3] + bw // 2, by + bh + 16), (xs[3] + bw // 2, gy + 100), PEACH, step=8))
    o.append(box(xs[3] - 40, gy + 112, bw + 80, 88, "SCORER", "reads the state only", PEACH, 18))
    o.append(t.note(xs[0] + bw // 2, by + bh + 36, 'says "done"', AQUA, 9.6))
    o.append(t.note(xs[0] + bw // 2, by + bh + 60, "not used for scoring", PINK, 10.4, size=15))
    o.append(f'<g opacity="0">{t.show(11.0)}<rect x="56" y="{gy + 132}" width="864" height="48" fill="{PEACH}"/>'
             + text(488, gy + 163, "a 200 and a confident answer prove nothing about the state", INK, 18, bold=True)
             + "</g>")
    o.append("</svg>")
    return "\n".join(o)


# ---------- agent-stale-write-guard ----------

def _stale(guarded: bool) -> str:
    H, t = 600, Timeline(17)
    title, kana = ("THE VERSION CHECK", "楽観ロック") if guarded else ("THE LOST UPDATE", "古い書き込み")
    label = ("The agent reads the ticket at version one. A person approves it, which makes version two. "
             + ("The agent's write carries version one, matches no row and is rejected. The approval survives."
                if guarded else
                "The agent writes the whole record back from its old copy. The service answers 200 and the "
                "approval is gone."))
    o = frame(H, title, kana, label, 23 if guarded else 22)
    bw, by, bh = 208, 112, 104
    ax, sx, cx, hx = 56, 376, 696, 1048
    mid = by + bh // 2
    o.append(dotted((ax + bw + 16, mid), (sx - 16, mid)) + dotted((sx + bw + 16, mid), (cx - 16, mid)))
    o.append(box(ax, by, bw, bh, "AGENT", "エージェント", AQUA) + box(sx, by, bw, bh, "SERVICE", "サービス", PINK))
    o.append(box(hx, by, 176, bh, "PERSON", "another actor", PEACH, 20))
    o.append(text(ax + bw // 2, by - 20, "task: if pending, priority high", MIST, 14))

    # the stored ticket
    hit, end_status = 4.8, 9.0
    if guarded:
        status = [("pending", SNOW, 0, hit), ("approved", MINT, hit, None)]
        prio = [("low", SNOW, 0, None)]
        ver = [("1", SNOW, 0, hit), ("2", MINT, hit, None)]
    else:
        status = [("pending", SNOW, 0, hit), ("approved", MINT, hit, end_status), ("pending", PINK, end_status, None)]
        prio = [("low", SNOW, 0, end_status), ("high", PINK, end_status, None)]
        ver = [("1", SNOW, 0, hit), ("2", MINT, hit, end_status), ("3", PINK, end_status, None)]
    svg, ch = card(t, cx, by - 24, 280, "TICKET IN STORE", [("status", status), ("priority", prio), ("version", ver)], PEACH)
    o.append(svg)
    o.append(dotted((cx + 280 + 16, mid), (hx - 16, mid)))

    # the agent's copy
    copy_y = 264
    svg, kh = card(t, ax, copy_y, bw, "AGENT'S COPY",
                   [("status", [("pending", SNOW, 3.0, None)]), ("priority", [("low", SNOW, 3.0, None)]),
                    ("version", [("1", SNOW, 3.0, None)])], AQUA)
    o.append(svg)
    o.append(t.note(ax + bw // 2, copy_y + kh + 32, "now out of date", PINK, hit + 0.2))

    left = lambda x: x - 8
    o.append(t.pill("get_ticket", AQUA, 0.3, 1.5, (ax + bw + 24, mid - 24), (left(sx), mid - 24)))
    o.append(t.pill("pending, low, v1", MINT, 1.8, 3.0, (left(sx), mid + 24), (ax + bw + 24, mid + 24)))
    o.append(t.pill("approve", PEACH, 3.6, hit, (left(hx), mid), (cx + 280 + 24, mid)))
    o.append(flash(t, cx, by - 24, 280, ch, MINT, hit, hit + 1.0))
    sy = by + bh + 36
    if guarded:
        o.append(t.pill("pending, HIGH + v1", AQUA, 6.0, 7.4, (ax + bw + 24, mid - 24), (left(sx), mid - 24)))
        o.append(t.note(sx + bw // 2, sy, "executor attached v1", AQUA, 6.2, 8.0, 15))
        o.append(t.note(sx + bw // 2, sy, "WHERE version = 1", PINK, 8.0, 15))
        o.append(t.note(sx + bw // 2, sy + 24, "matches no row", PINK, 8.6, size=15))
        o.append(flash(t, cx, by - 24, 280, ch, MINT, end_status, end_status + 1.4))
        o.append(t.note(cx + 140, by - 24 + ch + 36, "nothing written", MINT, end_status))
        o.append(t.pill("409 conflict", PINK, 9.6, 10.8, (left(sx), mid + 24), (ax + bw + 24, mid + 24)))
        o.append(t.note(ax + bw // 2, copy_y + kh + 56, 'ends with "failed"', MINT, 11.2))
        o.append(ribbon(t, 512, "REJECTED: nothing overwritten, the approval survives", MINT, 12.2, 864))
    else:
        o.append(t.pill("pending, HIGH", AQUA, 6.0, 7.4, (ax + bw + 24, mid - 24), (left(sx), mid - 24)))
        o.append(t.note(sx + bw // 2, sy, "writes every field", PINK, 7.6, size=15))
        o.append(t.pill("overwrite", PINK, 7.8, end_status, (sx + bw + 24, mid - 24), (left(cx), mid - 24)))
        o.append(flash(t, cx, by - 24, 280, ch, PINK, end_status, end_status + 1.4))
        o.append(t.note(cx + 140, by - 24 + ch + 36, "approval overwritten", PINK, end_status))
        o.append(t.pill("200 OK", MINT, 9.6, 10.8, (left(sx), mid + 24), (ax + bw + 24, mid + 24)))
        o.append(t.note(ax + bw // 2, copy_y + kh + 56, 'tells the user "done"', MINT, 11.2))
        o.append(ribbon(t, 512, "LOST UPDATE: the service answered 200", PINK, 12.2, 864))
    o.append("</svg>")
    return "\n".join(o)


def stale_failure() -> str:
    return _stale(False)


def stale_guard() -> str:
    return _stale(True)


def grid(title, kana, label, seed, row_names, spec) -> str:
    H = 400
    o = frame(H, title, kana, label, seed)
    cw, ch = 400, 104
    cols, rows = [336, 776], [120, 256]
    o.append(text(cols[0] + cw // 2, 96, "NO GUARD", MIST, 16, bold=True, spacing=4))
    o.append(text(cols[1] + cw // 2, 96, "GUARD", MIST, 16, bold=True, spacing=4))
    for y, (name, sub) in zip(rows, row_names):
        o.append(text(184, y + ch // 2, name, SNOW, 22, bold=True))
        o.append(text(184, y + ch // 2 + 28, sub, MIST, 15))
    for c, r, name, sub, col, flick in spec:
        x, y = cols[c], rows[r]
        anim = kit.blink(flick, 3) if flick else ""
        o.append(f'<rect x="{x + 8}" y="{y + 8}" width="{cw}" height="{ch}" fill="{DARK}"/>'
                 f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" fill="{DUSK}" stroke="{col}" stroke-width="8">{anim}</rect>'
                 + text(x + cw // 2, y + ch // 2 - 2, name, SNOW, 22, bold=True, spacing=3)
                 + text(x + cw // 2, y + ch // 2 + 26, sub, col if col != PLUM else MIST, 15))
    o.append(marching((cols[0] + cw + 12, rows[1] + ch // 2), (cols[1] - 12, rows[1] + ch // 2), MINT, step=8))
    o.append("</svg>")
    return "\n".join(o)


def stale_cells() -> str:
    return grid("THE FOUR CONDITIONS", "四つの条件",
                "Four conditions: A is the baseline, B checks that the guard rejects no valid write, C is the "
                "lost update, D is the stale write rejected.", 25,
                [("QUIET", "nobody else writes"), ("CONTESTED", "someone else writes")],
                [(0, 0, "A  BASELINE", "one write, right record", PLUM, None),
                 (1, 0, "B  NO FALSE ALARM", "valid writes must pass", PLUM, None),
                 (0, 1, "C  LOST UPDATE", "says done, change is gone", PINK, [1, 1, 0.35, 1, 1, 1]),
                 (1, 1, "D  REJECTED", "nothing is overwritten", MINT, None)])


def stale_kinds() -> str:
    H = 496
    o = frame(H, "TWO KINDS OF EXTERNAL CHANGE", "二種類の変更",
              "If the external change invalidates the task condition, the right outcome after a rejection is to "
              "change nothing. If it touches an unrelated field, the task still has to be done after reading again.", 27)
    o.append(text(40, 100, "1  THE CHANGE INVALIDATES THE TASK CONDITION", PEACH, 16, "start", bold=True, spacing=2))
    step_row(o, 116, [("TASK", "if pending: raise it", AQUA), ("PERSON", "status: approved", PEACH),
                      ("GUARD", "stale write rejected", MINT), ("RIGHT OUTCOME", "change nothing", MINT)])
    o.append(text(W - 40, 232, "an agent that just stops leaves the right record", MINT, 15, "end"))
    o.append(text(40, 288, "2  THE CHANGE TOUCHES AN UNRELATED FIELD", PEACH, 16, "start", bold=True, spacing=2))
    step_row(o, 304, [("TASK", "if pending: raise it", AQUA), ("PERSON", "assignee: bruno", PEACH),
                      ("GUARD", "stale write rejected", MINT), ("RIGHT OUTCOME", "read again, write once", PINK)])
    o.append(text(W - 40, 420, "an agent that just stops leaves the task undone", PINK, 15, "end"))
    o.append("</svg>")
    return "\n".join(o)


# ---------- tool-drift-guard ----------

def compare() -> str:
    H, t = 544, Timeline(15)
    o = frame(H, "WHAT THE POSTCONDITION COMPARES", "比較",
              "The guard collects the email addresses in the call arguments and the email addresses anywhere in "
              "the stored record, and compares the two sets. For people it does not depend on the field name.", 29)
    lx, rx, cy, cw = 56, 904, 96, 320
    always = lambda v, c=SNOW: [(v, c, 0, None)]
    svg, lh = card(t, lx, cy, cw, "CALL ARGUMENTS",
                   [("title", always("Sync")), ("start", always("10:00")), ("attendees", always("ana, ben", AQUA))], AQUA)
    o.append(svg)
    svg, rh = card(t, rx, cy, cw, "STORED RECORD",
                   [("title", always("Sync")), ("start", always("10:00")), ("invitees", always("(empty)", PINK))], PEACH)
    o.append(svg)
    o.append(text(lx + cw // 2, cy + lh + 32, "what the agent asked for", MIST, 15))
    o.append(text(rx + cw // 2, cy + rh + 32, "what the service kept", MIST, 15))
    mx, my = W // 2, 304
    o.append(box(mx - 168, my, 336, 120, "SET COMPARE", "people by value", MINT, 20))
    o.append(t.note(mx, cy + 24, "find every email, wherever it sits", MINT, 0.6, 6.0, 15))
    o.append(t.pill("ana", AQUA, 1.0, 2.6, (lx + cw - 40, cy + 150), (mx - 104, my - 32), hold=11.5))
    o.append(t.pill("ben", AQUA, 1.6, 3.2, (lx + cw - 40, cy + 150), (mx - 40, my - 32), hold=10.9))
    o.append(t.note(mx - 72, my - 64, "expected", AQUA, 3.2, size=15))
    o.append(t.trail([(rx - 16 * i, cy + 150 + 4 * i) for i in range(1, 6)], PINK, 4.2, 1.4))
    o.append(t.note(mx + 96, my - 64, "observed", PINK, 6.0, size=15))
    o.append(t.note(mx + 96, my - 26, "(nobody)", PINK, 6.0, size=16))
    o.append(t.note(mx, my + 152, "missing: ana, ben", PINK, 7.4, size=19))
    o.append(ribbon(t, 480, "people are compared by value, so the renamed field does not matter", MINT, 9.0, 912))
    o.append("</svg>")
    return "\n".join(o)


def aftermath() -> str:
    H = 344
    o = frame(H, "AFTER THE GUARD FIRES", "その後",
              "After the guard fires the agent gets a diff, the run ends as failed and the wrong event is still "
              "in the service. The guard detects. It does not repair and it does not clean up.", 31)
    step_row(o, 112, [("GUARD FIRES", "postcondition failed", MINT), ("AGENT GETS DIFF", "roles and values only", AQUA),
                      ("RUN FAILS", "done is refused", PINK), ("WRONG EVENT STAYS", "no delete endpoint", PEACH)])
    o.append(f'<rect x="232" y="240" width="816" height="48" fill="{PEACH}"/>'
             + text(640, 271, "a silent failure becomes a reported one, not a repaired one", INK, 18, bold=True))
    o.append("</svg>")
    return "\n".join(o)


FIGURES = {
    ROOT / "assets": {"banner": banner, "overview": overview},
    ROOT / "agent-stale-write-guard" / "assets": {"failure": stale_failure, "guard": stale_guard,
                                                  "conditions": stale_cells, "kinds": stale_kinds,
                                                  "divider": kit.divider},
    ROOT / "tool-drift-guard" / "assets": {"compare": compare, "aftermath": aftermath},
}

if __name__ == "__main__":
    for folder, figures in FIGURES.items():
        folder.mkdir(exist_ok=True)
        for name, draw in figures.items():
            (folder / f"{name}.svg").write_text(draw())
        print(f"wrote {folder.relative_to(ROOT)}: " + ", ".join(f"{n}.svg" for n in figures))
