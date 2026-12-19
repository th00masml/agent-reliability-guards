"""Draws the README artwork as pixel-art SVG.

    python assets/build.py

Everything sits on a coarse grid of square cells so it reads as pixel art.
Animation steps are discrete for the same reason.
"""
from __future__ import annotations

import random
from pathlib import Path

HERE = Path(__file__).parent
P = 8                      # one "pixel" in SVG units
GW, GH = 160, 48           # banner grid
INK, DUSK, PLUM, ROSE, PEACH = "#15102b", "#2a2350", "#4b3a70", "#b9789a", "#f0b7b0"
TEAL, MIST, SNOW, AQUA, PINK, SEA = "#2f5266", "#8fb8c4", "#e8e4ee", "#7fd6d9", "#f29bbd", "#1b1a3d"
TORII = "#9a3f57"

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
}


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


def banner() -> str:
    rng = random.Random(3)
    W, H = GW * P, GH * P
    horizon = 36
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'shape-rendering="crispEdges" role="img" aria-label="tool-drift-guard">']
    # sky in flat bands, dithered at the seams
    bands = [(0, INK), (14, DUSK), (21, PLUM), (29, ROSE), (33, PEACH)]
    for i, (y, col) in enumerate(bands):
        end = bands[i + 1][0] if i + 1 < len(bands) else horizon
        o.append(px(0, y, GW, end - y, col))
        if i:
            for x in range(0, GW, 2):
                o.append(px(x + (i % 2), y, fill=bands[i - 1][1]))
                o.append(px(x + 1 - (i % 2), y - 1, fill=col))
    # stars
    for _ in range(38):
        x, y = rng.randrange(GW), rng.randrange(18)
        o.append(f'<rect x="{x * P}" y="{y * P}" width="{P}" height="{P}" fill="{SNOW}">'
                 + blink([1, 0.2, 1, 1, 0.5, 1], rng.choice([3, 4, 5]), rng.uniform(0, 5)) + "</rect>")
    # moon with cut stripes
    cx, cy, r = 118, 24, 9
    for dy in range(-r, r + 1):
        if dy > 1 and dy % 2 == 0:
            continue
        half = int((r * r - dy * dy) ** 0.5)
        o.append(px(cx - half, cy + dy, 2 * half + 1, 1, PINK if dy < 3 else ROSE))
    # mountain with snow cap
    peak_x, peak_y = 74, 20
    for y in range(peak_y, horizon):
        half = int((y - peak_y) * 1.9) + 2
        o.append(px(peak_x - half, y, 2 * half, 1, TEAL))
        if y < peak_y + 5:
            o.append(px(peak_x - half, y, 2 * half, 1, SNOW))
        elif y == peak_y + 5:
            for x in range(peak_x - half, peak_x + half, 3):
                o.append(px(x, y, 2, 1, SNOW))
    # sea
    o.append(px(0, horizon, GW, GH - horizon, SEA))
    for _ in range(46):
        x, y, w = rng.randrange(GW - 8), rng.randrange(horizon + 1, GH), rng.randrange(2, 7)
        near_moon = abs(x - cx) < 16
        o.append(f'<rect x="{x * P}" y="{y * P}" width="{w * P}" height="{P}" fill="{PINK if near_moon else TEAL}">'
                 + blink([0.9, 0.3, 0.6, 0], rng.choice([2, 3, 4]), rng.uniform(0, 4)) + "</rect>")
    # torii gate and a figure with an umbrella
    tx = 18
    o += [px(tx - 2, 24, 22, 1, TORII), px(tx - 1, 25, 20, 1, TORII), px(tx + 1, 28, 16, 1, TORII),
          px(tx + 2, 26, 2, 13, TORII), px(tx + 14, 26, 2, 13, TORII), px(tx + 8, 26, 2, 2, TORII)]
    fx = tx + 8
    o += [px(fx - 2, 32, 5, 1, PEACH), px(fx - 1, 31, 3, 1, PEACH), px(fx, 33, 1, 1, INK),
          px(fx, 34, 1, 1, SNOW), px(fx, 35, 1, 3, INK)]
    # title in a pixel font with an offset shadow
    title = "TOOL-DRIFT-GUARD"
    gx, gy = (GW - len(title) * 7 + 2) // 2, 5
    o.append(f'<g opacity="0.75">{word(title, gx + 1, gy + 1, PINK)}</g>')
    o.append(f'<g opacity="0.6">{word(title, gx - 1, gy, AQUA)}'
             + '<animateTransform attributeName="transform" type="translate" calcMode="discrete" dur="4s" '
               f'values="0,0;-{P},0;0,0;0,0;{P},0;0,0" repeatCount="indefinite"/></g>')
    o.append(word(title, gx, gy, SNOW))
    o.append(f'<text x="{W // 2}" y="{17 * P}" font-family="Menlo, Consolas, \'MS Gothic\', monospace" '
             f'font-size="22" text-anchor="middle" fill="{PEACH}" letter-spacing="10">書いたら、読み返す'
             + blink([1, 1, 1, 0.4, 1, 1, 1, 1, 0.7, 1], 6) + "</text>")
    # rain, falling one cell at a time
    steps = GH
    values = ";".join(f"0,{i * P}" for i in range(steps))
    drops = []
    for _ in range(90):
        x, y = rng.randrange(GW), rng.randrange(GH)
        for yy in (y, y - GH):
            drops.append(px(x, yy, 1, 2, MIST))
    o.append(f'<g opacity="0.45">{"".join(drops)}<animateTransform attributeName="transform" type="translate" '
             f'calcMode="discrete" dur="2.4s" values="{values}" repeatCount="indefinite"/></g>')
    o.append("</svg>")
    return "\n".join(o)


def failure() -> str:
    W, H, D = 1280, 416, 12
    mono = "font-family=\"Menlo, Consolas, 'MS Gothic', monospace\""

    def op(times, vals):
        kt = ";".join(f"{t / D:.4f}" for t in times)
        return (f'<animate attributeName="opacity" calcMode="discrete" dur="{D}s" repeatCount="indefinite" '
                f'keyTimes="{kt}" values="{";".join(map(str, vals))}"/>')

    def move(t0, t1, a, b, y, steps=14):
        pts = [(a, y)] + [(a + (b - a) * i // steps // P * P if False else round((a + (b - a) * i / steps) / P) * P, y)
                          for i in range(steps + 1)] + [(b, y)]
        times = [0] + [t0 + (t1 - t0) * i / steps for i in range(steps + 1)] + [D]
        kt = ";".join(f"{t / D:.4f}" for t in times)
        return (f'<animateTransform attributeName="transform" type="translate" calcMode="discrete" dur="{D}s" '
                f'repeatCount="indefinite" keyTimes="{kt}" values="{";".join(f"{x},{y}" for x, y in pts)}"/>')

    def box(x, label, kana, col):
        return (f'<rect x="{x + 8}" y="104" width="224" height="104" fill="{INK}"/>'
                f'<rect x="{x}" y="96" width="224" height="104" fill="{DUSK}" stroke="{col}" stroke-width="8"/>'
                f'<text x="{x + 112}" y="146" {mono} font-size="26" font-weight="700" text-anchor="middle" '
                f'fill="{SNOW}" letter-spacing="4">{label}</text>'
                f'<text x="{x + 112}" y="176" {mono} font-size="15" text-anchor="middle" fill="{col}" '
                f'letter-spacing="3">{kana}</text>')

    def pill(w, text, col, anim):
        return (f'<g opacity="0">{anim}<rect x="{-w // 2}" y="-16" width="{w}" height="32" fill="{col}"/>'
                f'<text x="0" y="6" {mono} font-size="16" font-weight="700" text-anchor="middle" fill="{INK}">{text}</text></g>')

    def note(x, y, text, col, times, vals, size=17):
        return f'<text x="{x}" y="{y}" {mono} font-size="{size}" text-anchor="middle" fill="{col}" opacity="0">{op(times, vals)}{text}</text>'

    rng = random.Random(5)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'shape-rendering="crispEdges" role="img" aria-label="The agent sends the old field name, the service '
         f'drops it and answers OK, the guard reads the event back and reports the mismatch">']
    o.append(f'<rect width="{W}" height="{H}" fill="{INK}"/><rect y="{H - 96}" width="{W}" height="96" fill="{SEA}"/>')
    for x in range(0, W, 16):
        o.append(f'<rect x="{x}" y="{H - 104}" width="8" height="8" fill="{SEA}"/>')
    for _ in range(30):
        x, y = rng.randrange(W // P) * P, rng.randrange(8) * P
        o.append(f'<rect x="{x}" y="{y}" width="{P}" height="{P}" fill="{SNOW}">' + blink([1, 0.2, 1, 0.6], rng.choice([3, 4, 5]), rng.uniform(0, 4)) + "</rect>")
    for a, b in ((312, 528), (760, 976)):
        for x in range(a, b, 24):
            o.append(f'<rect x="{x}" y="144" width="8" height="8" fill="{PLUM}"/>')
    o.append(box(80, "AGENT", "エージェント", AQUA) + box(528, "SERVICE", "サービス", PINK) + box(976, "STORE", "ストア", PEACH))
    o.append(note(192, 76, "schema from the old API", MIST, [0, 12], [1, 1], 15))
    o.append(note(640, 76, "new API, field renamed", ROSE, [0, 12], [1, 1], 15))
    o.append(pill(200, "attendees: [a, b]", AQUA, op([0, 0.2, 2.2, 12], [0, 1, 0, 0]) + move(0.2, 2.0, 312, 520, 120)))
    o.append(note(640, 236, "unknown field dropped", PINK, [0, 2.4, 11.4, 12], [0, 1, 0, 0]))
    o.append(pill(64, "OK", "#a8e6b0", op([0, 3, 4.8, 12], [0, 1, 0, 0]) + move(3.0, 4.6, 520, 312, 168)))
    o.append(pill(184, "people: nobody", PEACH, op([0, 3, 4.8, 12], [0, 1, 0, 0]) + move(3.0, 4.6, 760, 968, 148)))
    o.append(note(192, 236, 'agent would say "done"', "#a8e6b0", [0, 5, 8.6, 12], [0, 1, 0, 0]))
    o.append(note(1088, 236, "event stored, nobody invited", PEACH, [0, 5, 11.4, 12], [0, 1, 0, 0]))
    # guard read-back as a stepped path of blocks
    path = [(192, y) for y in range(256, 296, 16)] + [(x, 296) for x in range(192, 1096, 24)] + [(1088, y) for y in range(280, 248, -16)]
    for i, (x, y) in enumerate(path):
        t = 6.2 + 1.4 * i / len(path)
        o.append(f'<rect x="{x - 4}" y="{y}" width="8" height="8" fill="{AQUA}" opacity="0">{op([0, t, 11.4, 12], [0, 1, 0, 0])}</rect>')
    o.append(note(640, 336, "GUARD reads the event back", AQUA, [0, 6.4, 11.4, 12], [0, 1, 0, 0], 20))
    o.append(note(640, 384, "expected a, b / observed nobody: done is refused", PINK, [0, 8.6, 11.4, 12], [0, 1, 0, 0], 20))
    o.append(note(192, 236, "agent must fix it or say failed", PINK, [0, 8.8, 11.4, 12], [0, 1, 0, 0]))
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    (HERE / "banner.svg").write_text(banner())
    (HERE / "failure.svg").write_text(failure())
    print("wrote banner.svg and failure.svg")
