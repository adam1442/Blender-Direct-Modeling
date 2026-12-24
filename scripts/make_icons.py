#!/usr/bin/env python3
"""Generate src/bdm/ui/icons_data.py: original vector icons on a 24 x 24 grid.

Each icon is ``(strokes, fills)``: strokes are polylines, fills are convex
polygons drawn in the accent colour. Run after editing: python scripts/make_icons.py
"""

import math
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "src" / "bdm" / "ui" / "icons_data.py"


def path(*points):
    return [(float(x), float(y)) for x, y in points]


def loop(*points):
    return path(*points, points[0])


def arc(cx, cy, rx, ry, start=0, end=360, steps=20):
    count = max(3, int(steps * abs(end - start) / 360))
    return [
        (round(cx + rx * math.cos(math.radians(start + (end - start) * i / count)), 2),
         round(cy + ry * math.sin(math.radians(start + (end - start) * i / count)), 2))
        for i in range(count + 1)
    ]


def dot(x, y, r=2.4):
    return arc(x, y, r, r, steps=10)[:-1]


def arrow(x1, y1, x2, y2, head=3.5):
    angle = math.atan2(y2 - y1, x2 - x1)
    wing = [
        (round(x2 - head * math.cos(angle + d), 2), round(y2 - head * math.sin(angle + d), 2))
        for d in (0.6, -0.6)
    ]
    return [path((x1, y1), (x2, y2)), path(wing[0], (x2, y2), wing[1])]


TOP = [(12, 21), (20, 17), (12, 13), (4, 17)]
CUBE = [loop(*TOP), path((4, 17), (4, 7), (12, 3), (20, 7), (20, 17)), path((12, 13), (12, 3))]
SQUARE = loop((5, 5), (19, 5), (19, 19), (5, 19))


def icons():
    return {
        "duplicate": ([loop((3, 3), (14, 3), (14, 14), (3, 14)), path((9, 14), (9, 21), (21, 21), (21, 9), (14, 9))],
                      [[(3, 3), (14, 3), (14, 14), (3, 14)]]),
        "align": ([path((4, 3), (4, 21)), loop((4, 14), (20, 14), (20, 19), (4, 19)),
                   loop((4, 5), (13, 5), (13, 10), (4, 10))], [[(4, 14), (20, 14), (20, 19), (4, 19)]]),
        "through": ([loop((3, 3), (15, 3), (15, 15), (3, 15)), loop((9, 9), (21, 9), (21, 21), (9, 21))],
                    [[(9, 9), (15, 9), (15, 15), (9, 15)]]),
        "snap": ([path((5, 21), (5, 11)) + arc(12, 11, 7, 7, 180, 360) + path((19, 11), (19, 21)),
                  path((9, 21), (9, 11)) + arc(12, 11, 3, 3, 180, 360) + path((15, 11), (15, 21))],
                 [[(5, 17), (9, 17), (9, 21), (5, 21)], [(15, 17), (19, 17), (19, 21), (15, 21)]]),
        "select_all": ([SQUARE, path((8, 12), (11, 9), (16, 15))], []),
        "deselect": ([SQUARE, path((9, 9), (15, 15)), path((9, 15), (15, 9))], []),
        "box": (CUBE, [TOP]),
        "cylinder": ([arc(12, 18, 7, 3), path((5, 18), (5, 6)), path((19, 18), (19, 6)),
                      arc(12, 6, 7, 3, 180, 360)], [arc(12, 18, 7, 3)[:-1]]),
        "sphere": ([arc(12, 12, 9, 9), arc(12, 12, 9, 3.5, 180, 360), arc(12, 12, 3.5, 9, 90, 270)],
                   []),
        "cone": ([path((5, 6), (12, 21), (19, 6)), arc(12, 6, 7, 3)], [arc(12, 6, 7, 3)[:-1]]),
        "torus": ([arc(12, 12, 10, 7), arc(12, 13, 4.5, 2.2), arc(12, 11, 4.5, 2.2, 200, 340)], []),
        "extrude": ([loop((12, 11), (20, 7), (12, 3), (4, 7)), path((4, 7), (4, 10)),
                     path((20, 7), (20, 10)), *arrow(12, 10, 12, 22)],
                    [[(12, 11), (20, 7), (12, 3), (4, 7)]]),
        "boolean": ([loop((3, 3), (15, 3), (15, 15), (3, 15)), arc(15, 15, 6.5, 6.5)],
                    [[(9, 15), (10, 11), (12, 9), (15, 9), (15, 15)]]),
        "fillet": ([path((4, 4), (4, 12)), arc(12, 12, 8, 8, 180, 90), path((12, 20), (20, 20)),
                    path((20, 20), (20, 4), (4, 4))], []),
        "chamfer": ([loop((4, 4), (4, 13), (13, 20), (20, 20), (20, 4))],
                    [[(4, 13), (13, 20), (11, 21), (3, 15)]]),
        "offset": ([loop((8, 8), (16, 8), (16, 16), (8, 16)), loop((3, 3), (21, 3), (21, 21), (3, 21))],
                   [[(8, 8), (16, 8), (16, 16), (8, 16)]]),
        "delete": ([path((5, 6), (19, 18)), path((19, 6), (5, 18))], []),
        "rebuild": ([arc(12, 12, 8, 8, 40, 320), path((19, 21), (18.2, 17), (14.5, 17.5))], []),
        "apply_scale": ([loop((4, 4), (14, 4), (14, 14), (4, 14)), path((9, 20), (20, 20), (20, 9)),
                         path((15, 11), (18, 14), (22, 8))], []),
        "move": ([*arrow(12, 12, 12, 22), *arrow(12, 12, 12, 2), *arrow(12, 12, 22, 12),
                  *arrow(12, 12, 2, 12)], [dot(12, 12)]),
        "rotate": ([arc(12, 12, 8, 8, -30, 250), *arrow(8.2, 5.2, 11, 3.8, 4)], [dot(12, 12)]),
        "scale": ([loop((4, 4), (12, 4), (12, 12), (4, 12)), *arrow(12, 12, 21, 21, 5),
                   path((14, 4), (20, 4), (20, 10))], [[(4, 4), (12, 4), (12, 12), (4, 12)]]),
        "frame": ([path((3, 8), (3, 3), (8, 3)), path((16, 3), (21, 3), (21, 8)),
                   path((21, 16), (21, 21), (16, 21)), path((8, 21), (3, 21), (3, 16))], [dot(12, 12, 4)]),
        "projection": ([loop((8, 17), (16, 17), (21, 5), (3, 5)), path((12, 17), (12, 5))], []),
        "search": ([arc(10, 14, 6, 6), path((14.5, 9.5), (21, 3))], []),
        "add": ([path((12, 4), (12, 20)), path((4, 12), (20, 12))], []),
        "exit": ([path((13, 4), (4, 4), (4, 20), (13, 20)), *arrow(9, 12, 21, 12)], []),
        "select_vertex": ([SQUARE], [dot(19, 19, 3.5), dot(5, 5, 1.5)]),
        "select_edge": ([SQUARE], [[(17.5, 4), (20.5, 4), (20.5, 20), (17.5, 20)]]),
        "select_face": ([SQUARE], [[(8, 8), (16, 8), (16, 16), (8, 16)]]),
        "select_body": ([SQUARE], [[(5, 5), (19, 5), (19, 19), (5, 19)]]),
        "sketch": ([path((3, 3), (7, 4), (19, 16), (16, 19), (4, 7), (3, 3)), path((14, 17), (17, 14)),
                    path((10, 3), (21, 3))], []),
        "solid": (CUBE, [[(4, 17), (12, 13), (12, 3), (4, 7)]]),
        "modify": ([path((3, 20), (10, 20)), arc(10, 10, 10, 10, 90, 0), path((20, 10), (20, 3))],
                   [dot(17, 17, 3)]),
        "surface": ([arc(12, 2, 11, 9, 35, 145), arc(12, 11, 11, 9, 35, 145),
                     path((3, 7), (3, 16)), path((21, 7), (21, 16))], []),
        "transform": ([*arrow(5, 5, 5, 21), *arrow(5, 5, 21, 5)], [dot(5, 5)]),
        "view": ([arc(12, 5, 11, 12, 30, 150), arc(12, 19, 11, 12, 210, 330)], [dot(12, 12, 3.5)]),
        "io": ([path((4, 10), (4, 4), (20, 4), (20, 10)), *arrow(9, 9, 9, 21), *arrow(15, 21, 15, 9)],
               []),
    }


def render():
    lines = ['# SPDX-License-Identifier: GPL-3.0-or-later',
             '"""Generated by scripts/make_icons.py. Do not edit by hand."""', '', 'ICONS = {']
    for name, (strokes, fills) in icons().items():
        strokes = tuple(tuple((float(x), float(y)) for x, y in s) for s in strokes)
        fills = tuple(tuple((float(x), float(y)) for x, y in f) for f in fills)
        lines.append(f'    "{name}": ({strokes},\n        {fills}),')
    lines.append('}')
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {len(icons())} icons to {OUTPUT}")
