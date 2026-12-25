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
        **sketch_icons(),
    }


RECT = loop((3, 6), (21, 6), (21, 18), (3, 18))
GRID = [path((x, 4), (x, 20)) for x in (4, 12, 20)] + [path((4, y), (20, y)) for y in (4, 12, 20)]


def sketch_icons():
    """Sketch, curve-edit and construction-plane tools."""
    dots = lambda *points: [dot(x, y) for x, y in points]  # noqa: E731
    tilted = loop((3, 9), (15, 3), (21, 15), (9, 21))
    wave = path((3, 8), (6, 15), (9, 17), (12, 12), (15, 7), (18, 9), (21, 16))
    plane = loop((3, 7), (15, 3), (21, 17), (9, 21))
    return {
        "curve": ([wave], dots((3, 8), (21, 16))),
        "plane": ([plane], [dot(12, 12, 3)]),
        "line": ([path((5, 5), (19, 19))], dots((5, 5), (19, 19))),
        "polyline": ([path((3, 5), (9, 18), (15, 8), (21, 18))],
                     dots((3, 5), (9, 18), (15, 8), (21, 18))),
        "rectangle": ([RECT], dots((3, 6), (21, 18))),
        "rect_center": ([RECT], dots((12, 12), (21, 18))),
        "rect_3point": ([tilted], dots((3, 9), (15, 3), (21, 15))),
        "circle": ([arc(12, 12, 9, 9), path((12, 12), (21, 12))], dots((12, 12))),
        "circle_2point": ([arc(12, 12, 9, 9), path((3, 12), (21, 12))], dots((3, 12), (21, 12))),
        "circle_3point": ([arc(12, 12, 9, 9)], dots((3, 12), (12, 21), (19, 6))),
        "arc": ([arc(5, 5, 14, 14, 0, 90), path((5, 19), (5, 5), (19, 5))], dots((5, 5))),
        "arc_3point": ([arc(12, 6, 9, 12, 0, 180)], dots((3, 6), (21, 6), (12, 18))),
        "arc_tangent": ([path((3, 5), (10, 5)), arc(10, 12, 7, 7, 270, 450)], dots((10, 5))),
        "ellipse": ([arc(12, 12, 10, 6)], dots((12, 12))),
        "polygon": ([loop(*arc(12, 12, 9, 9, 30, 390, 6)[:-1])], dots((12, 12))),
        "slot": ([path((8, 7), (16, 7)) + arc(16, 12, 5, 5, 270, 450) + path((8, 17))
                  + arc(8, 12, 5, 5, 90, 270)], dots((8, 12), (16, 12))),
        "spline": ([wave], dots((3, 8), (12, 12), (21, 16))),
        "spline_cv": ([wave, path((3, 8), (8, 20), (15, 3), (21, 16))], dots((8, 20), (15, 3))),
        "trim": ([path((3, 12), (8, 12)), path((16, 12), (21, 12)), path((8, 4), (8, 20)),
                  path((16, 4), (16, 20)), path((10, 10), (14, 14)), path((10, 14), (14, 10))], []),
        "extend": ([path((3, 12), (9, 12)), path((19, 3), (19, 21)), *arrow(10, 12, 18, 12)], []),
        "curve_offset": ([path((4, 3), (4, 14), (15, 14)), path((9, 3), (9, 9), (20, 9))],
                         dots((15, 14))),
        "curve_fillet": ([path((4, 20), (4, 12)), arc(12, 12, 8, 8, 180, 270),
                          path((12, 4), (20, 4))], []),
        "curve_chamfer": ([path((4, 20), (4, 12), (12, 4), (20, 4))], dots((4, 12), (12, 4))),
        "join": ([path((3, 18), (12, 8), (21, 18))], dots((12, 8))),
        "explode": ([path((3, 15), (9, 8)), path((15, 8), (21, 15)), path((8, 19), (16, 19))], []),
        "construction": ([path((3, 3), (6, 6)), path((9, 9), (12, 12)), path((15, 15), (18, 18))],
                         dots((19, 5))),
        "spline_edit": ([wave, loop((10, 10), (14, 10), (14, 14), (10, 14))],
                        [[(10, 10), (14, 10), (14, 14), (10, 14)]]),
        "plane_xy": ([loop((3, 8), (14, 6), (21, 14), (10, 16))],
                     [[(3, 8), (14, 6), (21, 14), (10, 16)]]),
        "plane_xz": ([loop((5, 4), (19, 4), (19, 18), (5, 18))],
                     [[(5, 4), (19, 4), (19, 18), (5, 18)]]),
        "plane_yz": ([loop((8, 3), (17, 8), (17, 21), (8, 16))],
                     [[(8, 3), (17, 8), (17, 21), (8, 16)]]),
        "plane_face": ([*CUBE], [[(4, 17), (12, 13), (12, 3), (4, 7)]]),
        "plane_3point": ([plane], dots((3, 7), (21, 17), (9, 21))),
        "plane_view": ([plane, *arrow(12, 22, 12, 12)], []),
        "plane_grid": (GRID, []),
        "pushpull": ([loop((4, 4), (20, 4), (20, 10), (4, 10)), *arrow(12, 10, 12, 21)],
                     [[(4, 4), (20, 4), (20, 10), (4, 10)]]),
        "revolve": ([path((5, 3), (5, 21)), loop((9, 7), (14, 7), (14, 14), (9, 14)),
                     arc(5, 17, 13, 4, -70, 60), path((13, 22), (10, 20), (13, 19))],
                    [[(9, 7), (14, 7), (14, 14), (9, 14)]]),
        "slice": ([loop((4, 5), (16, 5), (16, 19), (4, 19)), path((9, 22), (20, 2))],
                  [[(4, 5), (16, 5), (16, 19), (4, 19)]]),
        "cut": ([loop((3, 6), (10, 6), (10, 18), (3, 18)), loop((14, 6), (21, 6), (21, 18), (14, 18)),
                 path((12, 2), (12, 22))], [[(14, 6), (21, 6), (21, 18), (14, 18)]]),
        "imprint": ([SQUARE, loop(*arc(12, 12, 4, 4, steps=14)[:-1])],
                    [list(arc(12, 12, 4, 4, steps=14)[:-1])]),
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
