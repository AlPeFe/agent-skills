#!/usr/bin/env python3
"""Trazos SVG con pulso de mano para el estilo draw. Sin dependencias.

  sketch.py circle|underline|arrow|star|frame [--seed N]   imprime un SVG
  sketch.py --demo CARPETA                                 crea una página de ejemplo
"""

from __future__ import annotations

import argparse
import math
import random
import shutil
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def smooth(p):
    """Puntos a curva Bézier (Catmull-Rom)."""
    d = f"M{p[0][0]:.1f} {p[0][1]:.1f}"
    for i in range(len(p) - 1):
        a, b, c, e = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, len(p) - 1)]
        d += (
            f"C{b[0] + (c[0] - a[0]) / 6:.1f} {b[1] + (c[1] - a[1]) / 6:.1f} "
            f"{c[0] - (e[0] - b[0]) / 6:.1f} {c[1] - (e[1] - b[1]) / 6:.1f} "
            f"{c[0]:.1f} {c[1]:.1f}"
        )
    return d


def wob(pts, seed, amp=1.6, step=26):
    """Trocea la polilínea y desplaza cada punto en perpendicular."""
    r = random.Random(seed)
    out = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        length = math.hypot(x2 - x1, y2 - y1) or 1
        n = max(1, int(length / step))
        for i in range(n):
            t, o = i / n, r.uniform(-amp, amp)
            out.append(
                (
                    x1 + (x2 - x1) * t - (y2 - y1) / length * o,
                    y1 + (y2 - y1) * t + (x2 - x1) / length * o,
                )
            )
    out.append((pts[-1][0] + r.uniform(-amp, amp), pts[-1][1] + r.uniform(-amp, amp)))
    return smooth(out)


def ellipse(cx, cy, rx, ry, turn=1.12, start=-2.4, n=18):
    """Con turn > 1 el trazo se pasa de la vuelta, como al rodear algo a mano."""
    return [
        (cx + rx * math.cos(start + i / n * turn * 2 * math.pi), cy + ry * math.sin(start + i / n * turn * 2 * math.pi))
        for i in range(n + 1)
    ]


def rect(x, y, w, h):
    """Rectángulo que no cierra del todo bien."""
    return [(x, y), (x + w, y + 2), (x + w - 2, y + h), (x + 2, y + h - 1), (x, y - 5)]


def path(pts, seed, amp=1.6, step=26, extra=""):
    return f'<path d="{wob(pts, seed, amp, step)}" {extra}/>'


def boil(shapes, seed, amp=1.6):
    """Tres versiones de [(puntos, atributos)] que el CSS va alternando."""
    return "".join(
        f'<g class="f f{f + 1}">'
        + "".join(path(p, seed + f * 97 + i, amp, extra=e) for i, (p, e) in enumerate(shapes))
        + "</g>"
        for f in range(3)
    )


def svg(cls, viewbox, inner, extra=""):
    return f'<svg class="{cls}" viewBox="{viewbox}" aria-hidden="true" focusable="false" {extra}>{inner}</svg>'


STRETCH = 'preserveAspectRatio="none"'
FIXED = 'vector-effect="non-scaling-stroke"'


def circle(seed=23):
    return svg("sk-circle", "0 0 400 160", boil([(ellipse(200, 80, 188, 66, 1.18, -2.9, 22), FIXED)], seed, 3.4), STRETCH)


def underline(seed=31):
    lines = [([(8, 22), (140, 14), (300, 20), (492, 10)], FIXED), ([(40, 38), (200, 28), (430, 30)], FIXED)]
    return svg("sk-under", "0 0 500 50", boil(lines, seed, 3), STRETCH)


def arrow(seed=5):
    body = path([(20, 6), (62, 30), (70, 70), (48, 116)], seed, 2.5)
    head = path([(26, 96), (48, 120), (72, 100)], seed + 1, 2)
    return svg("sk-arrow", "0 0 90 130", body + head)


def star(seed=3):
    pts = [
        (50 + (44 if i % 2 == 0 else 19) * math.cos(-math.pi / 2 + i * math.pi / 5),
         52 + (44 if i % 2 == 0 else 19) * math.sin(-math.pi / 2 + i * math.pi / 5))
        for i in range(11)
    ]
    return svg("sk-star", "0 0 100 100", path(pts, seed, 1.8, 14))


def frame(seed=800):
    outer = path([(0.6, 0.8), (99.3, 0.4), (99.6, 99.2), (0.4, 99.6), (0.8, 0.2)], seed, 0.45, 16, FIXED)
    inner = path([(1.4, 0.2), (98.6, 1.4), (99, 98.6), (1.1, 99), (0.2, 3)], seed + 100, 0.6, 22, FIXED + ' class="thin"')
    return svg("sk-frame", "0 0 100 100", outer + inner, STRETCH)


PIECES = {"circle": circle, "underline": underline, "arrow": arrow, "star": star, "frame": frame}


def mascot(seed=11):
    """Figura de relleno para la demo. Sustitúyela por un personaje propio."""
    fill = 'class="fill"'
    shapes = [
        (ellipse(100, 100, 74, 68), fill),
        ([(78, 164), (66, 214), (42, 220)], ""),
        ([(122, 164), (136, 214), (162, 218)], ""),
        ([(70, 130), (100, 144), (132, 126)], ""),
    ]
    eyes = (
        '<g class="eyes"><circle cx="76" cy="88" r="15"/><circle cx="126" cy="84" r="11"/>'
        '<g class="pupils"><circle class="pupil" cx="76" cy="88" r="6"/><circle class="pupil" cx="126" cy="84" r="4.5"/></g></g>'
    )
    return svg("sk-creature", "0 0 200 230", boil(shapes, seed) + eyes)


def placeholder(label):
    art = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='1500' height='1000'>"
        "<rect width='1500' height='1000' fill='%23cfc8b6'/>"
        f"<text x='750' y='540' font-size='120' text-anchor='middle' fill='%2318161b'>{label}</text></svg>"
    )
    return "data:image/svg+xml," + art.replace('"', "'").replace("<", "%3C").replace(">", "%3E")


def demo(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ASSETS, folder, dirs_exist_ok=True)
    shots = "".join(
        f"""
      <figure class="sk-shot">
        <button type="button" data-full="{placeholder(i)}" data-meta="photo {i}" aria-label="Open photo {i}">
          <img src="{placeholder(i)}" alt="placeholder {i}" width="1500" height="1000">{frame(800 + i)}
        </button>{star(i) if i == 2 else '<i class="tape"></i>' if i == 3 else ''}
        <figcaption>camera, lens, film</figcaption>
      </figure>"""
        for i in range(1, 4)
    )
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>draw style demo</title>
<link rel="stylesheet" href="draw.css">
<script src="draw.js" defer></script>
</head>
<body>
<main class="sk">
  <section class="sk-hello" data-shout="hi!" data-say="scroll down">
    <h1>hi, i&rsquo;m <span class="sk-mark">someone{circle()}</span><br>i make <span class="sk-mark">things{underline()}</span></h1>
    <p class="sk-jump"><a href="#board">my photos are down here</a>{arrow()}</p>
  </section>
  <section class="sk-notes" data-shout="me." data-say="that&rsquo;s me">
    <div class="sk-note n1"><p>One or two plain sentences about what you do all day.</p></div>
    <div class="sk-note n2"><h2>things i made</h2><p>A short list with links.</p></div>
    <div class="sk-note n3"><h2>when i go out</h2><p>What you do away from the desk.</p></div>
  </section>
  <section class="sk-board" id="board" data-shout="look!" data-say="tap one">
    <h2>photos</h2>
    <div class="sk-grid">{shots}
    </div>
  </section>
  <section class="sk-bye" data-shout="bye!" data-say="write to me">
    <h2>say hi</h2>
    <p><a href="#">email</a> &nbsp; <a href="#">code</a></p>
  </section>
  <div class="sk-shout" aria-hidden="true">hi!</div>
  <div class="sk-buddy" aria-hidden="true"><p class="sk-say">scroll down</p>{mascot()}</div>
  <dialog class="sk-view" aria-label="Photo">
    <figure><img alt=""><figcaption></figcaption></figure>
    <div class="sk-view-nav"><button type="button" data-step="-1">&larr; back</button><button type="button" data-close>close</button><button type="button" data-step="1">next &rarr;</button></div>
  </dialog>
</main>
</body>
</html>
"""
    (folder / "index.html").write_text(page, encoding="utf-8")
    print(folder / "index.html")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("piece", nargs="?", choices=sorted(PIECES))
    ap.add_argument("--seed", type=int)
    ap.add_argument("--demo", type=Path, metavar="CARPETA")
    args = ap.parse_args()
    if args.demo:
        demo(args.demo)
    elif args.piece:
        fn = PIECES[args.piece]
        print(fn() if args.seed is None else fn(args.seed))
    else:
        ap.error("indica una pieza o --demo CARPETA")


if __name__ == "__main__":
    main()
