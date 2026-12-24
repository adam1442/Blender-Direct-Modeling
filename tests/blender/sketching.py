"""Sketch tools, curve editing, planes and regions on real Blender data, headless.

blender --background --python-exit-code 1 --python tests/blender/sketching.py
"""

import importlib
import math
import os
import tempfile
import traceback

import addon_utils
import bpy

MODULE = "bl_ext.user_default.blender_direct_modeling"


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("OK:", message, flush=True)


def load(name):
    return importlib.import_module(f"{MODULE}.{name}")


def reset():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    for key in list(bpy.context.scene.keys()):
        if key.startswith("bdm_"):
            del bpy.context.scene[key]
    load("interaction.state").ui.reset()


def curves_():
    return [o for o in bpy.context.scene.objects if o.get("bdm_kind") == "wire"]


def region_areas():
    bpy.context.view_layer.update()
    return sorted(round(p, 3) for o in bpy.context.scene.objects if "bdm_regions" in o
                  for p in face_areas(o))


def face_areas(obj):
    totals = {}
    ids = obj.data.attributes["bdm_face_id"].data
    for polygon in obj.data.polygons:
        totals[ids[polygon.index].value] = totals.get(ids[polygon.index].value, 0.0) + polygon.area
    return totals.values()


def draw(shape, points, **options):
    result = bpy.ops.bdm.sketch(shape=shape, points=points, **options)
    check(result == {"FINISHED"}, f"{shape} drawn")
    return curves_()[-1] if curves_() else None


def select(*objects):
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj in objects)
    bpy.context.view_layer.objects.active = objects[0] if objects else None


def size(obj):
    bpy.context.view_layer.update()
    values = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return tuple(round(max(v[i] for v in values) - min(v[i] for v in values), 3) for i in range(3))


def refused(operator, **options):
    try:
        return operator(**options) == {"CANCELLED"}
    except RuntimeError:
        return True


def test_every_shape():
    reset()
    cases = {
        "LINE": "0,0;1,0", "POLYLINE": "0,0;1,0;1,1", "RECT_CORNER": "0,0;2,1",
        "RECT_CENTER": "0,0;2,1", "RECT_3POINT": "0,0;1,0;1,1", "CIRCLE": "0,0;1,0",
        "CIRCLE_2POINT": "0,0;2,0", "CIRCLE_3POINT": "1,0;0,1;-1,0",
        "ARC_CENTER": "0,0;1,0;0,1", "ARC_3POINT": "1,0;-1,0;0,1", "ELLIPSE": "0,0;2,0;0,1",
        "POLYGON": "0,0;1,0", "SLOT": "0,0;2,0;1,0.5", "SPLINE": "0,0;1,1;2,0",
        "SPLINE_CONTROL": "0,0;1,1;2,0",
    }
    for shape, points in cases.items():
        draw(shape, points)
        obj = bpy.context.scene.objects
        check(curves_(), f"{shape} is a curve body")
        for o in list(obj):
            bpy.data.objects.remove(o)
    draw("LINE", "0,0;1,0")
    draw("ARC_TANGENT", "1,0;2,1")
    check(len(curves_()) == 2, "tangent arc continues a line")
    reset()
    check(refused(bpy.ops.bdm.sketch, shape="LINE", points="0,0;0,0") and not curves_(),
          "a zero-length line is refused")


def test_regions_follow_the_curves():
    reset()
    draw("RECT_CORNER", "0,0;4,3")
    check(region_areas() == [12.0], "a rectangle gives one face")
    circle = draw("CIRCLE", "2,1.5;3,1.5")
    areas = region_areas()
    check(len(areas) == 2 and abs(sum(areas) - 12) < 0.05, "a circle inside makes a hole")
    select(circle)
    bpy.ops.bdm.delete()
    check(region_areas() == [12.0], "deleting the circle removes the hole")
    draw("LINE", "2,-1;2,4")
    check(region_areas() == [6.0, 6.0], "a crossing line splits the face")
    line = curves_()[-1]
    select(line)
    check(bpy.ops.bdm.curve_edit(action="CONSTRUCTION") == {"FINISHED"}, "construction toggled")
    check(region_areas() == [12.0], "construction geometry does not bound regions")
    select(line)
    bpy.ops.bdm.curve_edit(action="CONSTRUCTION")
    check(region_areas() == [6.0, 6.0], "and does again when switched back")


def test_extrude_a_region():
    reset()
    draw("RECT_CORNER", "0,0;2,2")
    region = next(o for o in bpy.context.scene.objects if "bdm_regions" in o)
    select(region)
    state = load("interaction.state").ui
    state.selection.mode = "FACE"
    picking = load("interaction.picking")
    original = picking.selected_refs
    picking.selected_refs = lambda context, kind: [(region, [0])]
    try:
        check(bpy.ops.bdm.extrude(value=3.0) == {"FINISHED"}, "a region face extrudes")
    finally:
        picking.selected_refs = original
    solid = bpy.context.view_layer.objects.active
    check(solid["bdm_kind"] == "solid" and size(solid) == (2.0, 2.0, 3.0),
          "extruding a profile makes a new solid")
    check(region_areas() == [4.0], "the region stays")


def test_curve_editing():
    reset()
    target = draw("LINE", "0,0;4,0")
    draw("LINE", "1,-1;1,1")
    draw("LINE", "3,-1;3,1")
    check(bpy.ops.bdm.trim(action="TRIM", picks="2,0,0") == {"FINISHED"}, "trim ran")
    check(len(target.data.edges) == 2, "the middle piece is gone")
    reset()
    target = draw("LINE", "0,0;1,0")
    draw("LINE", "3,-1;3,1")
    check(bpy.ops.bdm.trim(action="EXTEND", picks="1,0,0") == {"FINISHED"}, "extend ran")
    check(size(target)[0] == 3.0, "the line reaches the other one")

    reset()
    rect = draw("RECT_CORNER", "0,0;4,3")
    select(rect)
    check(bpy.ops.bdm.curve_offset(value=0.5) == {"FINISHED"}, "offset ran")
    check(len(curves_()) == 2 and size(curves_()[-1])[:2] == (5.0, 4.0), "offset is outward")
    check(len(region_areas()) == 2, "the offset bounds a new ring")
    select(rect)
    check(refused(bpy.ops.bdm.curve_offset, value=-5.0) and len(curves_()) == 2,
          "an impossible offset changes nothing")
    before = rect["bdm_brep"]
    select(rect)
    check(refused(bpy.ops.bdm.curve_corner, value=50.0) and rect["bdm_brep"] == before,
          "an oversized fillet changes nothing")
    check(bpy.ops.bdm.curve_corner(value=0.5) == {"FINISHED"}, "fillet ran")
    check(rect["bdm_brep"] != before, "the corners are rounded")
    select(rect)
    check(bpy.ops.bdm.curve_edit(action="EXPLODE") == {"FINISHED"}, "explode ran")
    parts = [o for o in curves_() if max(size(o)[:2]) <= 4.0]
    check(len(parts) == 8, "a filleted rectangle explodes into 8 curves")
    select(*parts)
    check(bpy.ops.bdm.curve_edit(action="JOIN") == {"FINISHED"}, "join ran")
    check(len(curves_()) == 2, "the pieces are one curve again")

    reset()
    rect = draw("RECT_CORNER", "0,0;4,3")
    select(rect)
    bpy.ops.bdm.curve_corner(value=0.5, chamfer=True)
    check(len(rect.data.edges) == 8, "chamfer cuts four corners")

    reset()
    spline = draw("SPLINE", "0,0;1,1;2,0")
    select(spline)
    check(bpy.ops.bdm.spline_edit(index=1, location="1,3,0") == {"FINISHED"}, "spline point moved")
    check(abs(size(spline)[1] - 3.0) < 0.05, "the spline passes through the new point")


def test_derived_regions_cannot_drift():
    reset()
    rect = draw("RECT_CORNER", "0,0;2,2")
    region = next(o for o in bpy.context.scene.objects if "bdm_regions" in o)
    select(region)
    bpy.ops.bdm.move(offset=(5, 0, 0))
    check(region_areas() == [4.0] and size(region)[:2] == (2.0, 2.0)
          and abs(region.matrix_world.translation.x) < 1e-6, "a moved region snaps back")
    select(rect)
    bpy.ops.bdm.move(offset=(5, 0, 0))
    xs = [(region.matrix_world @ v.co).x for v in region.data.vertices]
    check(min(xs) > 4.9, "regions follow a moved curve")
    select(rect)
    bpy.ops.bdm.duplicate(offset=(1, 1, 0))
    check(len(region_areas()) == 3, "a duplicate that overlaps makes three faces")
    bpy.ops.bdm.duplicate(offset=(9, 0, 0))
    check(sum("bdm_regions" in o for o in bpy.context.scene.objects) == 1,
          "there is one region object per plane")


def test_planes_and_persistence():
    reset()
    bridge = load("bridge.sketch")
    check(bpy.ops.bdm.plane(action="XZ") == {"FINISHED"}, "XZ plane chosen")
    rect = draw("RECT_CORNER", "0,0;2,1")
    check(size(rect) == (2.0, 0.0, 1.0), "curves are drawn on the active plane")
    check(region_areas() == [2.0], "regions work on XZ")
    check(bpy.ops.bdm.plane_3point(points="0,0,2;1,0,2;0,1,2") == {"FINISHED"}, "3-point plane")
    check(abs(bridge.active_plane(bpy.context.scene).origin[2] - 2) < 1e-6, "plane is stored")
    circle = draw("CIRCLE", "0,0;1,0")
    check(abs(circle.data.vertices[0].co.z - 2) < 1e-5, "curve lies on the 3-point plane")
    bpy.ops.bdm.plane(action="GRID")
    check(not bridge.grid_visible(bpy.context.scene), "grid can be hidden")

    region = next(o for o in bpy.context.scene.objects
                  if "bdm_regions" in o and abs(o.data.vertices[0].co.z - 2) < 1e-5)
    select(region)
    picking = load("interaction.picking")
    original = picking.selected_refs
    picking.selected_refs = lambda context, kind: [(region, [0])]
    try:
        check(bpy.ops.bdm.plane(action="FACE") == {"FINISHED"}, "plane from a face")
    finally:
        picking.selected_refs = original

    count = len(region_areas())
    path = os.path.join(tempfile.mkdtemp(), "sketch.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    check(len(region_areas()) == count and len(curves_()) == 2, "sketches survive save and load")
    check(load("bridge.sketch").active_plane(bpy.context.scene).name == "Face",
          "the active plane survives save and load")


def test_tools_are_registered():
    registry = load("tools.registry")
    ids = {t.id for t in registry.all_tools()}
    wanted = {f"SKT-{i:03d}" for i in range(1, 15)} | {f"CRV-{i:03d}" for i in range(1, 10)} \
        | {f"PLN-{i:03d}" for i in range(1, 8)}
    check(wanted <= ids, "every sketch, curve and plane tool is in the registry")
    keys = load("interaction.keymap").table(registry.all_tools())
    check(len(keys) > 20, "hotkeys do not collide")
    for tool in registry.all_tools():
        module, name = tool.operator.split(".")
        rna = getattr(getattr(bpy.ops, module), name).get_rna_type()
        check(all(p in rna.properties for p in tool.props), f"{tool.id} has a real operator")


def main():
    addon_utils.enable(MODULE, default_set=True)
    test_tools_are_registered()
    test_every_shape()
    test_regions_follow_the_curves()
    test_extrude_a_region()
    test_curve_editing()
    test_derived_regions_cannot_drift()
    test_planes_and_persistence()
    print("SKETCH TEST PASSED")


try:
    main()
except Exception:
    traceback.print_exc()
    if os.environ.get("GITHUB_ACTIONS"):
        print("::error::" + traceback.format_exc()[-1500:].replace("\n", "%0A"))
    raise SystemExit(1)
