# SPDX-License-Identifier: GPL-3.0-or-later
"""GPU drawing of the interface and the selection highlights."""

import math

import blf
import bpy
import gpu
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader

from ..bridge import document, sketch
from ..core import planes
from ..interaction import keymap, picking, snap_math
from ..interaction.mode import session, shows_interface
from ..interaction.state import ui
from ..tools import registry
from . import layout
from .icons_data import ICONS

BG = (0.075, 0.085, 0.105, 0.94)
PANEL = (0.14, 0.16, 0.19, 1.0)
HOVER = (0.22, 0.26, 0.31, 1.0)
ACCENT = (0.10, 0.74, 0.66, 1.0)
ACCENT_DIM = (0.08, 0.36, 0.34, 1.0)
TEXT = (0.90, 0.93, 0.95, 1.0)
MUTED = (0.55, 0.61, 0.67, 1.0)
ERROR = (1.0, 0.52, 0.40, 1.0)
SELECT = (1.0, 0.66, 0.12, 1.0)
PRESELECT = (0.45, 0.85, 1.0, 1.0)
GIZMO = {"X": (0.95, 0.33, 0.36, 1.0), "Y": (0.48, 0.82, 0.33, 1.0),
         "Z": (0.34, 0.60, 0.98, 1.0), "W": (0.86, 0.89, 0.92, 1.0)}
HOT = (1.0, 0.86, 0.22, 1.0)
CONSTRUCTION = (0.95, 0.55, 0.85, 1.0)
CURVE = (0.80, 0.90, 1.00, 1.0)

_shaders = {}


def _shader(name):
    if name not in _shaders:
        _shaders[name] = gpu.shader.from_builtin(name)
    return _shaders[name]


def _draw(kind, coords, color, shader="UNIFORM_COLOR"):
    program = _shader(shader)
    batch = batch_for_shader(program, kind, {"pos": coords})
    program.bind()
    program.uniform_float("color", color)
    batch.draw(program)


def _lines(segments, color, width):
    if not segments:
        return
    program = _shader("POLYLINE_UNIFORM_COLOR")
    batch = batch_for_shader(program, "LINES", {"pos": segments})
    program.bind()
    program.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    program.uniform_float("lineWidth", width)
    program.uniform_float("color", color)
    batch.draw(program)


def _rect(x, y, w, h, color, radius=0.0):
    r = min(radius, w / 2, h / 2)
    if r > 0:  # chamfered corners keep it cheap
        points = [(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
                  (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r)]
    else:
        points = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    triangles = [p for i in range(1, len(points) - 1) for p in (points[0], points[i], points[i + 1])]
    _draw("TRIS", triangles, color)


def _icon(name, x, y, size, color, fill):
    strokes, fills = ICONS.get(name, ((), ()))
    unit = size / 24.0
    triangles = [
        (x + p[0] * unit, y + p[1] * unit)
        for polygon in fills
        for i in range(1, len(polygon) - 1)
        for p in (polygon[0], polygon[i], polygon[i + 1])
    ]
    if triangles:
        _draw("TRIS", triangles, fill)
    segments = [
        (x + p[0] * unit, y + p[1] * unit)
        for stroke in strokes
        for a, b in zip(stroke, stroke[1:])
        for p in (a, b)
    ]
    _lines(segments, color, max(1.2, size / 16.0))


def _text(text, x, y, size, color, max_width=None, align="LEFT"):
    blf.size(0, size)
    if max_width is not None and blf.dimensions(0, text)[0] > max_width:
        while text and blf.dimensions(0, text + "..")[0] > max_width:
            text = text[:-1]
        text += ".."
    width = blf.dimensions(0, text)[0]
    if align == "CENTER":
        x -= width / 2
    elif align == "RIGHT":
        x -= width
    blf.position(0, round(x), round(y), 0)
    blf.color(0, *color)
    blf.draw(0, text)


def _widget(w, s):
    hover = ui.hover == w.id
    size = 11.0 * s
    color = TEXT if w.enabled else MUTED
    accent = ACCENT if w.enabled else MUTED
    middle = w.y + w.h / 2 - size * 0.36
    if w.kind == "bg":
        _rect(w.x, w.y, w.w, w.h, BG, 7 * s if w.id != "statusbar" else 0)
    elif w.kind == "group":
        _rect(w.x, w.y, w.w, w.h, ACCENT_DIM if w.active else HOVER if hover else PANEL, 6 * s)
        _icon(w.icon, w.x + w.w / 2 - 13 * s, w.y + 16 * s, 26 * s, TEXT, ACCENT)
        _text(w.label, w.x + w.w / 2, w.y + 4 * s, 9.0 * s, MUTED if not w.active else TEXT,
              w.w - 2 * s, "CENTER")
    elif w.kind in ("mode", "button", "option"):
        _rect(w.x, w.y, w.w, w.h, ACCENT_DIM if w.active else HOVER if hover else PANEL, 5 * s)
        if w.active:
            _rect(w.x + 5 * s, w.y, w.w - 10 * s, 2 * s, ACCENT)
        offset = 0.0
        if w.icon:
            icon = 20 * s
            left = w.x + (6 * s if w.label else (w.w - icon) / 2)
            _icon(w.icon, left, w.y + (w.h - icon) / 2, icon, color, accent)
            offset = icon + 8 * s
        if w.label:
            if w.icon:
                _text(w.label, w.x + offset, middle, size, color, w.w - offset - 2 * s)
            else:
                _text(w.label, w.x + w.w / 2, middle, size, color, w.w - 4 * s, "CENTER")
        if w.kind == "mode" and w.hotkey:
            _text(w.hotkey, w.x + w.w - 3 * s, w.y + w.h - 9 * s, 8.0 * s, MUTED, align="RIGHT")
    elif w.kind == "tool":
        _rect(w.x, w.y, w.w, w.h, HOVER if hover and w.enabled else PANEL, 4 * s)
        _icon(w.icon, w.x + 5 * s, w.y + (w.h - 20 * s) / 2, 20 * s, color, accent)
        _text(w.label, w.x + 32 * s, middle, size, color, w.w - 80 * s)
        _text(w.hotkey, w.x + w.w - 8 * s, middle, 10.0 * s, MUTED, align="RIGHT")
    elif w.kind == "title":
        _text(w.label, w.x + 6 * s, middle, 12.0 * s, ACCENT)
    elif w.kind == "field" and not w.hotkey:  # a full-width message row
        _text(w.label, w.x + 6 * s, middle, size, ERROR, w.w - 8 * s)
    elif w.kind == "field":
        _text(w.label, w.x + 6 * s, middle, size, MUTED, w.w * 0.4)
        _text(w.hotkey, w.x + w.w - 6 * s, middle, size,
              ERROR if w.label == "Problem" else TEXT, w.w * 0.62, "RIGHT")
    elif w.kind == "status":
        _text(w.label, w.x, middle, size, ERROR if ui.error else TEXT, w.w)
    elif w.kind == "hint":
        _text(w.label, w.x + w.w, middle, 10.0 * s, MUTED, w.w, "RIGHT")
    elif w.kind == "more":
        _text(w.label, w.x + w.w / 2, w.y, 10.0 * s, ACCENT, align="CENTER")
    elif w.kind == "tooltip":
        _rect(w.x, w.y, w.w, w.h, (0.02, 0.025, 0.035, 0.98), 4 * s)
        _text(w.label, w.x + 8 * s, w.y + w.h - 16 * s, size, TEXT, w.w - 10 * s)
        if w.hotkey:
            _text(w.hotkey, w.x + 8 * s, w.y + 7 * s, 10.0 * s, MUTED, w.w - 10 * s)


def _item(context, tool, active=False):
    try:
        enabled = bool(tool.availability(context))
    except (AttributeError, ReferenceError):
        enabled = False
    return layout.Item(tool.id, tool.label, tool.icon, keymap.label(tool.hotkey), enabled,
                       active, tool.description)


def _toggled(tool):
    if "mode" in tool.props:
        return tool.props["mode"] == ui.selection.mode
    return {"SEL-002": ui.through, "SNP-001": ui.snap.enabled}.get(tool.id, False)


def _outline(points, color, width):
    _lines([p for a, b in zip(points, points[1:] + points[:1]) for p in (a, b)], color, width)


def _indicator(context, region, s):
    """Snap marker: a different shape per target kind, with its name."""
    if ui.indicator is None or region.data is None:
        return
    kind, point = ui.indicator
    xy = view3d_utils.location_3d_to_region_2d(region, region.data, point)
    if xy is None:
        return
    x, y, r = xy[0], xy[1], 7.0 * s
    shapes = {
        "endpoint": [(-r, -r), (r, -r), (r, r), (-r, r)],
        "midpoint": [(-r, -r), (r, -r), (0, r)],
        "center": [(r, 0), (r * .7, r * .7), (0, r), (-r * .7, r * .7), (-r, 0),
                   (-r * .7, -r * .7), (0, -r), (r * .7, -r * .7)],
        "intersection": [(-r, -r), (0, 0), (-r, r), (0, 0), (r, r), (0, 0), (r, -r), (0, 0)],
        "edge": [(-r, -r), (r, r), (-r, r), (r, -r)],
        "face": [(0, -r), (r, 0), (0, r), (-r, 0)],
        "grid": [(-r, 0), (r, 0), (0, 0), (0, r), (0, -r), (0, 0)],
    }
    _outline([(x + dx, y + dy) for dx, dy in shapes[kind]], HOT, 2.0 * s)
    _text(snap_math.LABELS[kind], x + r + 4 * s, y - r - 9 * s, 11.0 * s, HOT)


def _sketch_labels(context, region, s):
    """Live dimensions next to the cursor."""
    if ui.sketch is None or region.data is None:
        return
    for point, texts in ui.sketch.labels:
        xy = view3d_utils.location_3d_to_region_2d(region, region.data, point)
        if xy is None:
            continue
        for row, text in enumerate(texts):
            x, y = xy[0] + 18 * s, xy[1] + (14 - 17 * row) * s
            blf.size(0, 11.0 * s)
            width = blf.dimensions(0, text)[0]
            _rect(x - 4 * s, y - 4 * s, width + 8 * s, 16 * s, BG, 3 * s)
            _text(text, x, y, 11.0 * s, HOT if text.startswith("> ") else TEXT)


def _segments(polylines, dashed=False, dash=0.0):
    result = []
    for points in polylines:
        for a, b in zip(points, points[1:]):
            if not dashed or dash <= 0:
                result += [a, b]
                continue
            length = math.dist(a, b)
            count = min(200, max(1, int(length / dash)))
            for i in range(0, count, 2):
                for t in (i / count, min(1.0, (i + 1) / count)):
                    result.append(tuple(p + (q - p) * t for p, q in zip(a, b)))
    return result


_dashes = {}


def _curve_segments(obj, dash):
    matrix = obj.matrix_world
    key = (obj.session_uid, obj[document.PROP_BREP][:32], round(dash, 6),
           tuple(v for row in matrix for v in row))
    if key not in _dashes:
        if len(_dashes) > 128:
            _dashes.clear()
        vertices = obj.data.vertices
        lines = [[tuple(matrix @ vertices[i].co) for i in edge.vertices] for edge in obj.data.edges]
        _dashes[key] = _segments(lines, dash > 0, dash)
    return _dashes[key]


def draw_sketch(context):
    """Plane grid, construction curves and the preview of a running tool."""
    s = context.preferences.system.ui_scale
    rv3d = context.region_data
    if rv3d is None:
        return
    size = max(rv3d.view_distance, 1e-3)
    if sketch.grid_visible(context.scene):
        plane = sketch.active_plane(context.scene)
        units = context.scene.unit_settings
        scale = units.scale_length if units.system != "NONE" else 1.0
        step = snap_math.grid_step(size * scale / 14.0, 1.0) / scale
        u0, v0 = planes.to_local(plane, tuple(rv3d.view_location))
        u0, v0 = round(u0 / step) * step, round(v0 / step) * step
        lines, half = [], 10
        for i in range(-half, half + 1):
            lines += [planes.to_world(plane, u0 + i * step, v0 - half * step),
                      planes.to_world(plane, u0 + i * step, v0 + half * step),
                      planes.to_world(plane, u0 - half * step, v0 + i * step),
                      planes.to_world(plane, u0 + half * step, v0 + i * step)]
        _lines(lines, (0.45, 0.6, 0.7, 0.16), 1.0 * s)
    for obj in context.visible_objects:
        if sketch.is_curve(obj):
            if sketch.is_construction(obj):
                _lines(_curve_segments(obj, size / 80.0), CONSTRUCTION, 2.0 * s)
            else:  # Blender's black wires are hard to see on a dark viewport
                _lines(_curve_segments(obj, 0.0), CURVE, 1.6 * s)
    overlay = ui.sketch
    if overlay is None:
        return
    _lines(_segments(overlay.guides), MUTED, 1.0 * s)
    _lines(_segments(overlay.removed), ERROR, 3.0 * s)
    _lines(_segments(overlay.lines, overlay.dashed, size / 80.0), ACCENT, 2.5 * s)
    if overlay.points:
        program = _shader("UNIFORM_COLOR")
        gpu.state.point_size_set(7.0 * s)
        batch = batch_for_shader(program, "POINTS", {"pos": [tuple(p) for p in overlay.points]})
        program.bind()
        program.uniform_float("color", HOT)
        batch.draw(program)


def build_layout(context, area, region):
    grouped = registry.grouped()
    hud = ui.hud
    hint = hud.hint if hud else (
        "Click / drag box / Ctrl+drag lasso  |  Shift adds  |  Double-click chain  |  "
        "1-4 modes  |  G R S  |  Shift+D copy  |  F search"
    )
    if context.mode != "OBJECT":
        hint = "Switch back to Object Mode to use Direct Modeling tools"
    return layout.build(
        region.width, region.height, context.preferences.system.ui_scale,
        layout.region_insets(area, region),
        groups=[(name, [_item(context, t) for t in grouped[name]])
                for name in registry.GROUPS if name in grouped],
        modes=[_item(context, t, _toggled(t))
               for t in grouped.get("Select", ())],
        flyout=ui.flyout, rail_scroll=ui.rail_scroll, flyout_scroll=ui.flyout_scroll,
        hover=ui.hover, hud=hud, message=ui.message, hint=hint,
    )


def draw_overlay():
    context = bpy.context
    area, region = context.area, context.region
    if area is None or not shows_interface(context.window, area, region):
        return
    s = context.preferences.system.ui_scale
    gpu.state.blend_set("ALPHA")
    if len(ui.region_shape) > 2:  # box / lasso: teal = inside only, orange = touching
        _outline(list(ui.region_shape), SELECT if ui.crossing else ACCENT, 1.5 * s)
    _indicator(context, region, s)
    _sketch_labels(context, region, s)
    result = build_layout(context, area, region)
    session.layout = result
    ui.rail_scroll, ui.flyout_scroll = result.rail_scroll, result.flyout_scroll
    gpu.state.blend_set("ALPHA")
    for widget in result.widgets:
        _widget(widget, result.scale)
    gpu.state.blend_set("NONE")


_cache = {}


def _highlight(obj, kind, ids):
    """World coordinates to draw for the selected sub-elements of one body."""
    matrix = obj.matrix_world
    key = (obj.session_uid, picking.stamp(obj), kind, tuple(sorted(ids)),
           tuple(v for row in matrix for v in row))
    if key in _cache:
        return _cache[key]
    mesh, wanted, coords = obj.data, set(ids), []
    name = {"face": document.ATTR_FACE, "edge": document.ATTR_EDGE,
            "vertex": document.ATTR_VERTEX}[kind]
    attribute = mesh.attributes.get(name)
    if attribute is not None:
        if kind == "face":
            mesh.calc_loop_triangles()
            for triangle in mesh.loop_triangles:
                if attribute.data[triangle.polygon_index].value in wanted:
                    coords.extend(matrix @ mesh.vertices[i].co for i in triangle.vertices)
        elif kind == "edge":
            for edge, item in zip(mesh.edges, attribute.data):
                if item.value in wanted:
                    coords.extend(matrix @ mesh.vertices[i].co for i in edge.vertices)
        else:
            coords = [matrix @ v.co for v, item in zip(mesh.vertices, attribute.data)
                      if item.value in wanted]
    if len(_cache) > 64:
        _cache.clear()
    _cache[key] = coords
    return coords


def _draw_sub(context, obj, kind, ids, color):
    coords = _highlight(obj, kind, ids)
    if not coords:
        return
    scale = context.preferences.system.ui_scale
    if kind == "face":
        _draw("TRIS", coords, (*color[:3], 0.38))
    elif kind == "edge":
        _lines(coords, color, 4.0 * scale)
    else:
        gpu.state.point_size_set(11.0 * scale)
        _draw("POINTS", coords, color)


def _draw_preselect(context):
    if ui.preselect is None:
        return
    wanted, mode, index = ui.preselect
    obj = picking.body_by_id(context, wanted)
    if obj is None or mode != ui.selection.mode:
        return
    if mode == "BODY":
        attribute = obj.data.attributes.get(document.ATTR_EDGE)
        if attribute is not None:
            ids = [item.value for item in attribute.data if item.value >= 0]
            _lines(_highlight(obj, "edge", ids), PRESELECT, 2.0 * context.preferences.system.ui_scale)
    else:
        _draw_sub(context, obj, mode.lower(), [index], PRESELECT)


def _draw_selection(context):
    mode = ui.selection.mode
    if mode == "BODY":
        return
    kind = mode.lower()
    if kind == "vertex":  # show what can be picked
        gpu.state.point_size_set(5.0)
        for obj in picking.bodies(context):
            attribute = obj.data.attributes.get(document.ATTR_VERTEX)
            if attribute is not None:
                ids = [item.value for item in attribute.data if item.value >= 0]
                coords = _highlight(obj, kind, ids)
                if coords:
                    _draw("POINTS", coords, ACCENT)
    for obj, ids in picking.selected_refs(context, kind):
        _draw_sub(context, obj, kind, ids, SELECT)


def _draw_gizmo(context):
    scale = context.preferences.system.ui_scale
    for handle in ui.gizmo:
        hot = handle.id == ui.hot_handle
        color = HOT if hot else GIZMO[handle.color]
        if handle.fill:
            triangles = [p for i in range(1, len(handle.fill) - 1)
                         for p in (handle.fill[0], handle.fill[i], handle.fill[i + 1])]
            _draw("TRIS", triangles, (*color[:3], 0.65 if hot else 0.28))
        segments = [p for line in handle.lines for a, b in zip(line, line[1:]) for p in (a, b)]
        _lines(segments, color, (4.5 if hot else 2.5) * scale)


def draw_scene():
    context = bpy.context
    if not session.active or context.mode != "OBJECT":
        return
    gpu.state.blend_set("ALPHA")
    gpu.state.depth_test_set("NONE")
    draw_sketch(context)
    if ui.hud is None:  # a running tool previews geometry, so ids are not stable
        _draw_selection(context)
        _draw_preselect(context)
    _draw_gizmo(context)
    gpu.state.point_size_set(1.0)
    gpu.state.blend_set("NONE")
