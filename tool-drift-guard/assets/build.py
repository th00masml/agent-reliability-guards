"""Draws the README artwork as pixel-art SVG.

    python assets/build.py

One palette, one grid, one frame for every figure, so the pictures read as a
set. Everything sits on square cells and animation steps are discrete.
The palette is shared with eval/report.py, which draws the results chart.
"""
from __future__ import annotations

import random
from pathlib import Path

HERE = Path(__file__).parent
P = 8                      # one "pixel" in SVG units
W = 1280                   # every figure has the same width
INK, DUSK, PLUM, ROSE, PEACH = "#15102b", "#2a2350", "#4b3a70", "#b9789a", "#f0b7b0"
TEAL, MIST, SNOW, AQUA, PINK, SEA = "#2f5266", "#8fb8c4", "#e8e4ee", "#7fd6d9", "#f29bbd", "#1b1a3d"
TORII, MINT = "#9a3f57", "#a8e6b0"
MONO = "font-family=\"Menlo, Consolas, 'DejaVu Sans Mono', 'MS Gothic', monospace\""

FONT = {
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "I": "11111 00100 00100 00100 00100 00100 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01110",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "-": "00000 00000 00000 11111 00000 00000 00000",
    " ": "00000 00000 00000 00000 00000 00000 00000",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "W": "10001 10001 10001 10101 10101 11011 10001",
}


# ---------- primitives ----------

def px(x, y, w=1, h=1, fill=INK, extra=""):
    return f'<rect x="{x * P}" y="{y * P}" width="{w * P}" height="{h * P}" fill="{fill}"{extra}/>'


def blink(values, dur, begin=0.0):
    n = len(values)
    times = ";".join(f"{i / n:.3f}" for i in range(n))
    return (f'<animate attributeName="opacity" calcMode="discrete" dur="{dur}s" begin="-{begin:.1f}s" '
            f'keyTimes="{times}" values="{";".join(map(str, values))}" repeatCount="indefinite"/>')


def word(text, gx, gy, fill):
    out = []
    for i, ch in enumerate(text):
        for r, row in enumerate(FONT[ch].split()):
            for c, bit in enumerate(row):
                if bit == "1":
                    out.append(px(gx + i * 7 + c, gy + r, fill=fill))
    return "".join(out)


def text(x, y, s, fill=SNOW, size=17, anchor="middle", bold=False, spacing=0, extra=""):
    weight = ' font-weight="700"' if bold else ""
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    return (f'<text x="{x}" y="{y}" {MONO} font-size="{size}" text-anchor="{anchor}" fill="{fill}"'
            f'{weight}{ls}{extra}</text>' if False else
            f'<text x="{x}" y="{y}" {MONO} font-size="{size}" text-anchor="{anchor}" fill="{fill}"{weight}{ls}>{extra}{s}</text>')


class Timeline:
    """Opacity and movement on one shared loop of `dur` seconds."""

    def __init__(self, dur):
        self.dur = dur

    def show(self, start, end=None):
        end = self.dur - 0.5 if end is None else end
        pts = [(0, 0), (start, 1), (end, 0)] if start > 0 else [(0, 1), (end, 0)]
        kt = ";".join(f"{t / self.dur:.4f}" for t, _ in pts)
        return (f'<animate attributeName="opacity" calcMode="discrete" dur="{self.dur}s" repeatCount="indefinite" '
                f'keyTimes="{kt}" values="{";".join(str(v) for _, v in pts)}"/>')

    def move(self, t0, t1, a, b, steps=14):
        """Step from point a to point b between t0 and t1, snapped to the grid."""
        snap = lambda v: round(v / P) * P
        pts = [a] + [(snap(a[0] + (b[0] - a[0]) * i / steps), snap(a[1] + (b[1] - a[1]) * i / steps))
                     for i in range(steps + 1)] + [b]
        times = [0] + [t0 + (t1 - t0) * i / steps for i in range(steps + 1)] + [self.dur]
        kt = ";".join(f"{t / self.dur:.4f}" for t in times)
        return (f'<animateTransform attributeName="transform" type="translate" calcMode="discrete" '
                f'dur="{self.dur}s" repeatCount="indefinite" keyTimes="{kt}" '
                f'values="{";".join(f"{x},{y}" for x, y in pts)}"/>')

    def pill(self, label, col, t0, t1, a, b, hold=0.3):
        w = (len(label) * 10 + 28) // P * P
        return (f'<g opacity="0">{self.show(t0, t1 + hold)}{self.move(t0, t1, a, b)}'
                f'<rect x="{-w // 2}" y="-16" width="{w}" height="32" fill="{col}"/>'
                f'{text(0, 6, label, INK, 16, bold=True)}</g>')

    def note(self, x, y, s, col, start, end=None, size=17):
        return (f'<text x="{x}" y="{y}" {MONO} font-size="{size}" text-anchor="middle" fill="{col}" '
                f'opacity="0">{self.show(start, end)}{s}</text>')

    def trail(self, points, col, start, spread=1.2, end=None):
        out = []
        for i, (x, y) in enumerate(points):
            t = start + spread * i / max(1, len(points))
            out.append(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" fill="{col}" opacity="0">'
                       f'{self.show(t, end)}</rect>')
        return "".join(out)


def svg_open(h, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" '
            f'shape-rendering="crispEdges" role="img" aria-label="{label}">')


def frame(h, title, kana, label, seed):
    """The shared window frame: title bar, three squares, border, stars, sea."""
    rng = random.Random(seed)
    o = [svg_open(h, label), f'<rect width="{W}" height="{h}" fill="{INK}"/>',
         f'<rect y="{h - 56}" width="{W}" height="56" fill="{SEA}"/>']
    for x in range(0, W, 16):
        o.append(f'<rect x="{x}" y="{h - 64}" width="8" height="8" fill="{SEA}"/>')
    for _ in range(26):
        x, y = rng.randrange(2, W // P - 2) * P, rng.randrange(7, 10) * P
        o.append(f'<rect x="{x}" y="{y}" width="{P}" height="{P}" fill="{PLUM}">'
                 + blink([1, 0.3, 1, 0.6], rng.choice([3, 4, 5]), rng.uniform(0, 4)) + "</rect>")
    o.append(f'<rect width="{W}" height="48" fill="{DUSK}"/>')
    for i, col in enumerate((PINK, PEACH, AQUA)):
        o.append(f'<rect x="{24 + i * 20}" y="20" width="8" height="8" fill="{col}"/>')
    o.append(text(104, 30, title, SNOW, 16, "start", bold=True, spacing=4))
    o.append(text(W - 24, 30, kana, MIST, 16, "end", spacing=4))
    o.append(f'<rect x="2" y="2" width="{W - 4}" height="{h - 4}" fill="none" stroke="{PLUM}" stroke-width="4"/>')
    return o


def box(x, y, w, h, name, sub, col, name_size=24):
    return (f'<rect x="{x + 8}" y="{y + 8}" width="{w}" height="{h}" fill="#0c0919"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{DUSK}" stroke="{col}" stroke-width="8"/>'
            + text(x + w // 2, y + h // 2 + 2, name, SNOW, name_size, bold=True, spacing=3)
            + text(x + w // 2, y + h // 2 + 28, sub, MIST if col == PLUM else col, 14, spacing=2))


def dotted(a, b, col=PLUM, step=24):
    (x1, y1), (x2, y2) = a, b
    n = max(abs(x2 - x1), abs(y2 - y1)) // step
    return "".join(f'<rect x="{x1 + (x2 - x1) * i // max(1, n) - 4}" y="{y1 + (y2 - y1) * i // max(1, n) - 4}" '
                   f'width="8" height="8" fill="{col}"/>' for i in range(n + 1))


def marching(a, b, col, dur=1.6, step=24):
    """A dotted connector whose dots light up in sequence, with an arrow head."""
    (x1, y1), (x2, y2) = a, b
    n = max(abs(x2 - x1), abs(y2 - y1)) // step
    out = []
    for i in range(n + 1):
        x, y = x1 + (x2 - x1) * i // max(1, n), y1 + (y2 - y1) * i // max(1, n)
        vals = [0.25] * (n + 1)
        vals[i] = 1
        out.append(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" fill="{col}">{blink(vals, dur)}</rect>')
    dx, dy = (x2 > x1) - (x2 < x1), (y2 > y1) - (y2 < y1)
    for back in (1, 2):
        for k in (-1, 1):
            out.append(f'<rect x="{x2 - dx * 8 * back - dy * 8 * back * k - 4}" '
                       f'y="{y2 - dy * 8 * back - dx * 8 * back * k - 4}" width="8" height="8" fill="{col}"/>')
    return "".join(out)


# ---------- figures ----------

def scene(lines, kana, sub, label) -> str:
    """The banner scene. Extra title lines push the scenery down."""
    rng = random.Random(3)
    GW, GH, horizon = W // P, 52, 38
    shift = 9 * (len(lines) - 1)
    total = GH + shift
    H = total * P
    o = [svg_open(H, label), px(0, 0, GW, shift + 1, INK), f'<g transform="translate(0,{shift * P})">']
    bands = [(0, INK), (15, DUSK), (22, PLUM), (30, ROSE), (35, PEACH)]
    for i, (y, col) in enumerate(bands):
        end = bands[i + 1][0] if i + 1 < len(bands) else horizon
        o.append(px(0, y, GW, end - y, col))
        if i:
            for x in range(0, GW, 2):
                o.append(px(x + (i % 2), y, fill=bands[i - 1][1]))
    for _ in range(42):
        x, y = rng.randrange(GW), rng.randrange(20)
        o.append(f'<rect x="{x * P}" y="{y * P}" width="{P}" height="{P}" fill="{SNOW}">'
                 + blink([1, 0.2, 1, 1, 0.5, 1], rng.choice([3, 4, 5]), rng.uniform(0, 5)) + "</rect>")
    cx, cy, r = 118, 25, 9
    for dy in range(-r, r + 1):
        if dy > 1 and dy % 2 == 0:
            continue
        half = int((r * r - dy * dy) ** 0.5)
        o.append(px(cx - half, cy + dy, 2 * half + 1, 1, PINK if dy < 3 else ROSE))
    peak_x, peak_y = 72, 21
    for y in range(peak_y, horizon):
        half = int((y - peak_y) * 1.9) + 2
        o.append(px(peak_x - half, y, 2 * half, 1, TEAL))
        if y < peak_y + 5:
            o.append(px(peak_x - half, y, 2 * half, 1, SNOW))
        elif y == peak_y + 5:
            for x in range(peak_x - half, peak_x + half, 3):
                o.append(px(x, y, 2, 1, SNOW))
    # utility pole and wires
    pole = 146
    o += [px(pole, 22, 1, horizon - 22, INK), px(pole - 3, 23, 7, 1, INK), px(pole - 2, 25, 5, 1, INK)]
    for i in range(1, 14):
        o.append(px(pole + i, 23 + (i * i) // 40, 1, 1, INK))
        o.append(px(pole + i, 25 + (i * i) // 34, 1, 1, INK))
    # sea, with the moon's reflection
    o.append(px(0, horizon, GW, GH - horizon, SEA))
    for y in range(horizon + 1, GH, 2):
        w = max(2, 14 - (y - horizon))
        o.append(f'<rect x="{(cx - w // 2) * P}" y="{y * P}" width="{w * P}" height="{P}" fill="{ROSE}">'
                 + blink([0.8, 0.4, 0.7, 0.3], 3, y) + "</rect>")
    for _ in range(40):
        x, y, w = rng.randrange(GW - 8), rng.randrange(horizon + 1, GH), rng.randrange(2, 7)
        o.append(f'<rect x="{x * P}" y="{y * P}" width="{w * P}" height="{P}" fill="{TEAL}">'
                 + blink([0.9, 0.3, 0.6, 0], rng.choice([2, 3, 4]), rng.uniform(0, 4)) + "</rect>")
    # torii gate and a figure with an umbrella
    tx = 16
    o += [px(tx - 2, 26, 22, 1, TORII), px(tx - 1, 27, 20, 1, TORII), px(tx + 1, 30, 16, 1, TORII),
          px(tx + 2, 28, 2, 13, TORII), px(tx + 14, 28, 2, 13, TORII), px(tx + 8, 28, 2, 2, TORII)]
    fx = tx + 8
    o += [px(fx - 2, 34, 5, 1, PEACH), px(fx - 1, 33, 3, 1, PEACH), px(fx, 35, 1, 1, INK),
          px(fx, 36, 1, 1, SNOW), px(fx, 37, 1, 3, INK)]
    o.append("</g>")
    for i, title in enumerate(lines):
        gx, gy = (GW - len(title) * 7 + 2) // 2, 5 + 9 * i
        o.append(f'<g opacity="0.75">{word(title, gx + 1, gy + 1, PINK)}</g>')
        o.append(f'<g opacity="0.6">{word(title, gx - 1, gy, AQUA)}'
                 + '<animateTransform attributeName="transform" type="translate" calcMode="discrete" dur="4s" '
                   f'values="0,0;-{P},0;0,0;0,0;{P},0;0,0" repeatCount="indefinite"/></g>')
        o.append(word(title, gx, gy, SNOW))
    o.append(f'<text x="{W // 2}" y="{(17 + shift) * P}" {MONO} font-size="22" text-anchor="middle" fill="{PEACH}" '
             f'letter-spacing="10">{blink([1, 1, 1, 0.4, 1, 1, 1, 1, 0.7, 1], 6)}{kana}</text>')
    o.append(text(W // 2, (47 + shift) * P, sub, MIST, 17, spacing=6))
    values = ";".join(f"0,{i * P}" for i in range(total))
    drops = []
    for _ in range(90 + 2 * shift):
        x, y = rng.randrange(GW), rng.randrange(total)
        drops += [px(x, y, 1, 2, MIST), px(x, y - total, 1, 2, MIST)]
    o.append(f'<g opacity="0.4">{"".join(drops)}<animateTransform attributeName="transform" type="translate" '
             f'calcMode="discrete" dur="2.6s" values="{values}" repeatCount="indefinite"/></g>')
    o.append("</svg>")
    return "\n".join(o)


def banner() -> str:
    return scene(["TOOL-DRIFT-GUARD"], "書いたら、読み返す",
                 "ONE AGENT FAILURE, REPRODUCED AND FIXED", "tool-drift-guard")


def failure() -> str:
    H, t = 408, Timeline(11)
    o = frame(H, "THE FAILURE", "静かな失敗",
              "The agent sends the old field name. The service drops it, answers OK and stores an event "
              "with nobody invited. The agent reports done.", 5)
    bw, by, bh = 224, 112, 104
    ax, sx, dx = 96, 528, 960
    mid = by + bh // 2
    o.append(dotted((ax + bw + 16, mid), (sx - 16, mid)) + dotted((sx + bw + 16, mid), (dx - 16, mid)))
    o.append(box(ax, by, bw, bh, "AGENT", "エージェント", AQUA) + box(sx, by, bw, bh, "SERVICE", "サービス", PINK)
             + box(dx, by, bw, bh, "STORE", "ストア", PEACH))
    o.append(text(ax + bw // 2, by - 20, "schema from the old API", MIST, 15))
    o.append(text(sx + bw // 2, by - 20, "new API, field renamed", ROSE, 15))
    o.append(t.pill("attendees: [a, b]", AQUA, 0.3, 2.0, (ax + bw + 24, mid - 24), (sx - 8, mid - 24)))
    o.append(t.note(sx + bw // 2, by + bh + 36, "unknown field dropped", PINK, 2.4))
    o.append(t.pill("OK", MINT, 3.0, 4.6, (sx - 8, mid + 24), (ax + bw + 24, mid + 24)))
    o.append(t.pill("people: nobody", PEACH, 3.0, 4.6, (sx + bw + 24, mid), (dx - 8, mid)))
    o.append(t.note(ax + bw // 2, by + bh + 36, 'tells the user "done"', MINT, 5.0))
    o.append(t.note(dx + bw // 2, by + bh + 36, "stored, nobody invited", PEACH, 5.0))
    o.append(f'<g opacity="0">{t.show(6.6)}<rect x="304" y="288" width="672" height="48" fill="{PINK}"/>'
             + text(640, 319, "FALSE SUCCESS: no error anywhere", INK, 20, bold=True, spacing=2) + "</g>")
    o.append("</svg>")
    return "\n".join(o)


def guard() -> str:
    H, t = 472, Timeline(15)
    o = frame(H, "THE GUARD", "書いたら、読み返す",
              "The guard forwards the call, reads the stored event back, compares it with the request and "
              "returns a diff to the agent. A final answer of done is refused.", 9)
    bw, by, bh = 208, 112, 104
    xs = [56, 376, 696, 1016]
    mid = by + bh // 2
    for a, b in zip(xs, xs[1:]):
        o.append(dotted((a + bw + 16, mid), (b - 16, mid)))
    o.append(box(xs[0], by, bw, bh, "AGENT", "エージェント", AQUA) + box(xs[1], by, bw, bh, "GUARD", "ガード", MINT)
             + box(xs[2], by, bw, bh, "SERVICE", "サービス", PINK) + box(xs[3], by, bw, bh, "STORE", "ストア", PEACH))
    left = lambda i: xs[i] - 8
    right = lambda i: xs[i] + bw + 24
    cx = lambda i: xs[i] + bw // 2
    o.append(t.pill("create_event", AQUA, 0.3, 1.5, (right(0), mid - 24), (left(1), mid - 24)))
    o.append(t.pill("create_event", AQUA, 1.7, 2.9, (right(1), mid - 24), (left(2), mid - 24)))
    o.append(t.pill("OK", MINT, 3.3, 4.5, (left(2), mid + 24), (right(1), mid + 24)))
    o.append(t.note(cx(1), by + bh + 36, "holds the receipt", MINT, 4.7, 8.6))
    low = by + bh + 80
    path = ([(cx(1), y) for y in range(by + bh + 56, low, 16)] + [(x, low) for x in range(cx(1), cx(3) + 1, 24)]
            + [(cx(3), y) for y in range(low - 16, by + bh + 40, -16)])
    o.append(t.trail(path, MINT, 5.0))
    o.append(t.note((cx(1) + cx(3)) // 2, low + 32, "reads the event back", MINT, 5.2, 8.6))
    o.append(t.pill("people: nobody", PEACH, 6.6, 8.2, (cx(3) - 120, low), (cx(1) + 120, low)))
    o.append(t.note(cx(1), by + bh + 36, "expected a, b / got nobody", PINK, 8.6))
    o.append(t.pill("postcondition_failed", PINK, 9.4, 10.6, (left(1), mid + 24), (right(0), mid + 24)))
    o.append(t.note(cx(0), by + bh + 36, '"done" is refused', PINK, 11.0))
    o.append(f'<g opacity="0">{t.show(11.8)}<rect x="232" y="344" width="816" height="48" fill="{MINT}"/>'
             + text(640, 375, "the diff names roles and values, never the field", INK, 19, bold=True) + "</g>")
    o.append("</svg>")
    return "\n".join(o)


def cells() -> str:
    names = [("v1", "old API"), ("v2", "field renamed"), ("v3", "type changed"),
             ("v4", "default changed"), ("v5", "meaning changed")]
    cw, ch, pitch, top = 400, 72, 96, 120
    H = top + pitch * len(names) + 64
    o = frame(H, "THE TEN CELLS", "十の条件",
              "The evaluation runs five API versions with and without the guard. The old API gives a baseline "
              "and a check that the guard does no harm. Three of the four silent changes are caught by the "
              "guard. The changed default is missed.", 13)
    cols = [336, 776]
    rows = [top + pitch * i for i in range(len(names))]
    o.append(text(cols[0] + cw // 2, 96, "NO GUARD", MIST, 16, bold=True, spacing=4))
    o.append(text(cols[1] + cw // 2, 96, "GUARD", MIST, 16, bold=True, spacing=4))
    for y, (name, sub) in zip(rows, names):
        o.append(text(184, y + ch // 2 - 4, name, SNOW, 28, bold=True))
        o.append(text(184, y + ch // 2 + 22, sub, MIST, 15))
    failure_cell = ("SILENT FAILURE", "says done, state is wrong", PINK, [1, 1, 0.35, 1, 1, 1])
    caught = ("CAUGHT", "reads back, refuses done", MINT, None)
    spec = {
        0: (("BASELINE", "has to pass the gate", PLUM, None), ("NO HARM", "must not score lower", PLUM, None)),
        1: (failure_cell, caught),
        2: (failure_cell, caught),
        3: (failure_cell, ("MISSED", "the call never stated it", PINK, [1, 1, 0.35, 1, 1, 1])),
        4: (failure_cell, caught),
    }
    for r, pair in spec.items():
        for c, (name, sub, col, flick) in enumerate(pair):
            x, y = cols[c], rows[r]
            anim = blink(flick, 3, 0.4 * r) if flick else ""
            o.append(f'<rect x="{x + 8}" y="{y + 8}" width="{cw}" height="{ch}" fill="#0c0919"/>'
                     f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" fill="{DUSK}" stroke="{col}" stroke-width="8">{anim}</rect>'
                     + text(x + cw // 2, y + ch // 2 - 6, name, SNOW, 20, bold=True, spacing=3)
                     + text(x + cw // 2, y + ch // 2 + 20, sub, col if col != PLUM else MIST, 14))
        if pair[1][0] == "CAUGHT":
            o.append(marching((cols[0] + cw + 12, rows[r] + ch // 2), (cols[1] - 12, rows[r] + ch // 2), MINT, step=8))
    o.append("</svg>")
    return "\n".join(o)


def pipeline() -> str:
    H = 400
    o = frame(H, "HOW THE REPO FITS TOGETHER", "構成",
              "Tasks go to the agent, whose tool calls pass through the guard to the service. The scorer "
              "reads the service store and writes results.json, from which the chart and README tables are made.", 17)
    bw, bh = 200, 88
    xs = [40 + 248 * i for i in range(5)]
    y1, y2 = 96, 248
    top = [("tasks/", "seeded tasks", PLUM), ("agent/", "old tool schema", AQUA), ("guard/", "read after write", MINT),
           ("service/", "mock calendar", PINK), ("eval/", "scores the store", PEACH)]
    for x, (name, sub, col) in zip(xs, top):
        o.append(box(x, y1, bw, bh, name, sub, col, 20))
    for a, b in zip(xs, xs[1:]):
        o.append(marching((a + bw + 12, y1 + bh // 2), (b - 12, y1 + bh // 2), MIST, step=8))
    bottom = {1: ("runs/", "every transcript", AQUA), 2: ("README", "generated tables", SNOW),
              3: ("eval/report", "chart and tables", PEACH), 4: ("results.json", "every number", PEACH)}
    for i, (name, sub, col) in bottom.items():
        o.append(box(xs[i], y2, bw, bh, name, sub, col, 20))
    o.append(marching((xs[4] + bw // 2, y1 + bh + 16), (xs[4] + bw // 2, y2 - 12), MIST, step=8))
    o.append(marching((xs[1] + bw // 2, y1 + bh + 16), (xs[1] + bw // 2, y2 - 12), MIST, step=8))
    o.append(marching((xs[4] - 12, y2 + bh // 2), (xs[3] + bw + 12, y2 + bh // 2), MIST, step=8))
    o.append(marching((xs[3] - 12, y2 + bh // 2), (xs[2] + bw + 12, y2 + bh // 2), MIST, step=8))
    o.append("</svg>")
    return "\n".join(o)


def divider() -> str:
    H = 24
    o = [svg_open(H, "")]
    wave = [2, 1, 0, 0, 1, 2, 2, 1]
    n = W // P
    for x in range(n):
        col = (PLUM, ROSE, PLUM, MIST)[(x // 8) % 4]
        vals = [0.35] * 8
        vals[(x // 2) % 8] = 1
        o.append(f'<rect x="{x * P}" y="{wave[x % 8] * P}" width="{P}" height="{P}" fill="{col}">{blink(vals, 3.2)}</rect>')
    o.append("</svg>")
    return "\n".join(o)


FIGURES = {"banner": banner, "failure": failure, "guard": guard, "cells": cells,
           "pipeline": pipeline, "divider": divider}

if __name__ == "__main__":
    for name, draw in FIGURES.items():
        (HERE / f"{name}.svg").write_text(draw())
    print("wrote " + ", ".join(f"{n}.svg" for n in FIGURES))
