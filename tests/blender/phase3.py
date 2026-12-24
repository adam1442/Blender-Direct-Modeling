"""Selection, snapping and transforms on real Blender data, headless.

blender --background --python-exit-code 1 --python tests/blender/phase3.py

Modal input cannot be driven without a window; tests/gui/interaction.py does
that (Linux, not in CI). Here: the operators' ``execute`` paths, and picking and
snapping against a view matrix computed in background mode.
"""

import importlib
import math
import os
import tempfile
import traceback
from types import SimpleNamespace

import addon_utils
import bpy
from bpy_extras import view3d_utils
from mathutils import Euler, Matrix, Vector

MODULE = "bl_ext.user_default.blender_direct_modeling"


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("OK:", message)


def load(name):
    return importlib.import_module(f"{MODULE}.{name}")


def near(a, b, tolerance=1e-3):
    return all(abs(x - y) <= tolerance for x, y in zip(a, b))


def reset():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    ui = load("interaction.state").ui
    ui.reset()
    bpy.context.scene.cursor.location = (0, 0, 0)


def box(location=(0, 0, 0), size=2.0):
    bpy.context.scene.cursor.location = location
    bpy.ops.bdm.add_box(width=size, depth=size, height=size)
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.context.view_layer.update()
    return bpy.context.view_layer.objects.active


def curve(shape, name):
    obj = load("bridge.document").create_object(bpy.context, shape, name)
    bpy.context.view_layer.update()
    return obj


def bounds(obj):
    bpy.context.view_layer.update()
    low, high = load("tools.align").world_bounds(obj)
    return tuple(low), tuple(high)


def select(*objects):
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj in objects)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.context.view_layer.update()


def test_curve_transforms():
    reset()
    primitives = load("core.primitives")
    document = load("bridge.document")
    circle = curve(primitives.make_circle(1.0), "Circle")
    check(circle["bdm_kind"] == "wire" and len(circle.data.polygons) == 0, "a circle is a curve body")
    select(circle)
    check(bpy.ops.bdm.move(offset=(1, 2, 0)) == {"FINISHED"} and near(circle.location, (1, 2, 0)),
          "move a curve")
    check(bpy.ops.bdm.rotate(value=math.pi / 2, axis="X") == {"FINISHED"}
          and near(bounds(circle)[1], (2, 2, 1)), "rotate a curve")
    check(bpy.ops.bdm.scale(value=2.0) == {"FINISHED"} and near(bounds(circle)[1], (3, 2, 2)),
          "uniform scale of a curve")
    check(bpy.ops.bdm.scale(value=2.0, axis="X") == {"FINISHED"}
          and near(bounds(circle)[1], (5, 2, 2)), "axis scale of a curve is baked")
    before = circle["bdm_brep"]
    check(bpy.ops.bdm.duplicate(offset=(0, 5, 0)) == {"FINISHED"}
          and sum(o["bdm_kind"] == "wire" for o in bpy.data.objects) == 2,
          "duplicate a curve")
    copy = bpy.context.view_layer.objects.active
    check(copy != circle and copy["bdm_body_id"] != circle["bdm_body_id"]
          and copy.data != circle.data and copy["bdm_brep"] == before
          and near(copy.location, (1, 7, 0)) and near(circle.location, (1, 2, 0)),
          "the copy is independent")
    check(document.has_shape(copy) and list(bpy.context.selected_objects) == [copy],
          "only the copy is selected")


def test_pivots():
    reset()
    first, second = box((0, 0, 0)), box((4, 0, 0))
    select(first, second)
    check(bpy.ops.bdm.rotate(value=math.pi, axis="Z") == {"FINISHED"}
          and near(first.location, (4, 0, 0)), "median pivot swaps the two bodies")
    check(bpy.ops.bdm.rotate(value=math.pi / 2, axis="Z", pivot="INDIVIDUAL") == {"FINISHED"}
          and near(first.location, (4, 0, 0)) and near(second.location, (0, 0, 0)),
          "individual pivots keep every centre")
    check(bpy.ops.bdm.scale(value=2.0, pivot="ORIGIN") == {"FINISHED"}
          and near(first.location, (8, 0, 0)), "scale about the world origin")
    check(bpy.ops.bdm.scale(value=0.5, pivot="PICKED", pivot_point=(8, 0, 0)) == {"FINISHED"}
          and near(second.location, (4, 0, 0)), "scale about a picked point")


def test_align():
    reset()
    big, small = box((0, 0, 0), 4.0), box((7, 3, 1), 2.0)
    select(big, small)
    check(bpy.ops.bdm.align(axes={"X"}, mode="CENTER") == {"FINISHED"}
          and near(small.location, (0, 3, 1)), "align centres on X to the active body")
    select(big, small)
    check(bpy.ops.bdm.align(axes={"Y", "Z"}, mode="MIN") == {"FINISHED"}
          and near(small.location, (0, -1, -1)), "align lower sides on Y and Z")
    select(small)
    check(bpy.ops.bdm.align(axes={"X"}, mode="MIN", target="ORIGIN") == {"FINISHED"}
          and near(small.location, (1, -1, -1)), "align to the world origin")


def view(rotation=(1.0, 0.0, 0.6), width=1200, height=800, units_per_pixel=0.01):
    """An orthographic view built by hand: background mode never draws one.

    (RegionView3D.update() crashes Blender 5.3 without a window.)
    ``view3d_utils`` only reads these attributes.
    """
    turn = Euler(rotation).to_quaternion().to_matrix().to_4x4()
    camera = turn @ Matrix.Translation((0, 0, 20.0))
    projection = Matrix.Diagonal(
        (2.0 / (width * units_per_pixel), 2.0 / (height * units_per_pixel), -0.001, 1.0))
    return (SimpleNamespace(width=width, height=height),
            SimpleNamespace(view_matrix=camera.inverted(),
                            perspective_matrix=projection @ camera.inverted(),
                            is_perspective=False, view_perspective="ORTHO"))


def test_picking_and_snapping():
    reset()
    picking = load("interaction.picking")
    snapping = load("interaction.snapping")
    ui = load("interaction.state").ui
    primitives = load("core.primitives")
    first, second = box((-2, 0, 0)), box((2, 0, 0))
    region, rv3d = view()

    def at(point):
        return tuple(view3d_utils.location_3d_to_region_2d(region, rv3d, Vector(point)))

    check(region.width > 100 and at((0, 0, 0)) is not None, "background view projects points")
    context = bpy.context
    top = at((-2, 0, 1))
    for mode, point, message in (("FACE", top, "face"), ("EDGE", at((-2, -1, 1)), "edge"),
                                 ("VERTEX", at((-1, -1, 1)), "vertex")):
        obj, index = picking.under_mouse(context, region, rv3d, point, mode=mode)
        check(obj == first and index >= 0, f"BVH / screen-space pick of a {message}")
    check(picking.under_mouse(context, region, rv3d, at((2, 0, 1)), mode="BODY") == (second, -1),
          "body pick")
    check(picking.under_mouse(context, region, rv3d, (2.0, 2.0), mode="FACE") == (None, -1),
          "empty space")

    everything = ((0, 0), (region.width, 0), (region.width, region.height), (0, region.height))
    check(len(picking.in_region(context, region, rv3d, everything, False, "FACE")) == 6,
          "box takes the visible faces")
    ui.through = True
    check(len(picking.in_region(context, region, rv3d, everything, False, "FACE")) == 12
          and len(picking.in_region(context, region, rv3d, everything, False, "EDGE")) == 24,
          "select-through takes hidden ones too")
    ui.through = False
    partly = ((0, 0), (top[0], 0), (top[0], region.height), (0, region.height))
    check(not picking.in_region(context, region, rv3d, partly, False, "BODY")
          and picking.in_region(context, region, rv3d, partly, True, "BODY") == [(first, -1)],
          "window versus crossing selection")

    ui.selection.set_mode("EDGE")
    check(len(picking.pick_chain(context, region, rv3d, at((-2, -1, 1)), False)) == 4
          and len(ui.selection.refs()) == 4, "double-click selects an edge loop")
    ui.selection.set_mode("BODY")

    def snap(point, kinds, exclude=()):
        x, y = at(point)
        return snapping.find(context, region, rv3d, (x + 3, y - 2), set(kinds), exclude)

    every = load("interaction.snap_math").KINDS
    for kind, point in (("endpoint", (-1, -1, 1)), ("midpoint", (-2, -1, 1)),
                        ("center", (-2, 0, 1))):
        found = snap(point, every)
        check(found and found[0] == kind and near(found[1], point), f"snap to {kind}")
    for kind, point in (("edge", (-1.6, -1, 1)), ("face", (-2.4, 0.3, 1))):
        found = snap(point, every)
        check(found and found[0] == kind and abs(found[1].z - 1) < 1e-4, f"snap on {kind}")
    found = snap((0.02, -3.01, 0), ("grid",))
    check(found and found[0] == "grid" and found[1].z == 0
          and near(found[1], (0, -3, 0), 0.05), "snap to the grid")
    check(snap((-1, -1, 1), ("endpoint",), (first,)) is None, "moving bodies are excluded")
    curve(primitives.make_polyline([(-1, -4, 0), (1, -4, 0)]), "A")
    crossing = curve(primitives.make_polyline([(0.5, -5, 0), (0.5, -3, 0)]), "B")
    found = snap((0.5, -4, 0), ("intersection",))
    check(found and near(found[1], (0.5, -4, 0)), "snap to where two curves cross")
    check(picking.under_mouse(context, region, rv3d, at((0.5, -3.5, 0)), mode="BODY")[0] == crossing,
          "curves are picked by distance on screen")


def test_persistence():
    reset()
    circle = curve(load("core.primitives").make_circle(1.0), "Circle")
    select(circle)
    bpy.ops.bdm.duplicate(offset=(3, 0, 0))
    path = os.path.join(tempfile.mkdtemp(), "curves.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    bodies = [o for o in bpy.data.objects if o.get("bdm_kind") == "wire"]
    check(len({o["bdm_body_id"] for o in bodies}) == 2, "curve bodies survive save and load")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=False)
    if MODULE not in bpy.context.preferences.addons:
        addon_utils.enable(MODULE, default_set=True)
    test_curve_transforms()
    test_pivots()
    test_align()
    test_picking_and_snapping()
    test_persistence()
    print("PHASE 3 TEST PASSED")


try:
    main()
except BaseException:
    detail = traceback.format_exc()[-1500:]
    print("::error title=Blender phase 3 test::" + detail.replace("%", "%25").replace("\n", "%0A"))
    raise
