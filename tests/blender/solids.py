"""Phase 5 tools on real Blender data, headless: exact volumes of the results.

blender --background --python-exit-code 1 --python tests/blender/solids.py
"""

import importlib
import math
import traceback

import addon_utils
import bpy
from mathutils import Matrix, Vector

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
    bpy.context.scene.cursor.location = (0, 0, 0)
    load("interaction.state").ui.reset()


def shape(obj):
    return load("bridge.document").get_shape(obj)


def volume(obj):
    return load("core.measure").volume(shape(obj))


def near(value, expected, message):
    check(abs(value - expected) < 1e-4 * max(1.0, abs(expected)),
          f"{message}: {value:.5f} == {expected:.5f}")


def bodies(kind="solid"):
    return [o for o in bpy.context.scene.objects if o.get("bdm_kind") == kind
            and "bdm_regions" not in o]


def add(operator="add_box", at=(0, 0, 0), **options):
    bpy.context.scene.cursor.location = at
    before = set(bpy.context.scene.objects)
    check(getattr(bpy.ops.bdm, operator)(**options) == {"FINISHED"}, f"{operator} at {at}")
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.context.view_layer.update()
    return (set(bpy.context.scene.objects) - before).pop()


def select(*objects):
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj in objects)
    bpy.context.view_layer.objects.active = objects[0] if objects else None


def face_id(obj, normal, smallest=False):
    ops = load("core.ops")
    topology = load("core.topology").Topology(shape(obj))
    area = load("core.measure").area
    found = []
    for index in range(topology.face_count):
        if not ops.is_planar(shape(obj), index):
            continue
        world = obj.matrix_world.to_3x3() @ Vector(ops.face_frame(shape(obj), index)[1])
        if world.normalized().dot(Vector(normal)) > 0.999:
            found.append((area(topology.face(index)), index))
    return sorted(found)[0 if smallest else -1][1]


def pick(obj, kind, *ids):
    """Select sub-elements exactly as a click in the viewport would."""
    ui = load("interaction.state").ui
    picking = load("interaction.picking")
    select(obj)
    ui.selection.clear()
    for index in ids:
        ui.selection.pick(ref(obj, kind, index), extend=True)


def ref(obj, kind, index):
    picking = load("interaction.picking")
    return load("core.selection").Ref(picking.body_id(obj), kind, index, picking.stamp(obj))


def run(operator, **options):
    try:
        return operator(**options)
    except RuntimeError as exc:  # a reported error surfaces as RuntimeError
        print("refused:", exc)
        return {"CANCELLED"}


def top(obj, operator="extrude", **options):
    pick(obj, "face", face_id(obj, (0, 0, 1)))
    return run(getattr(bpy.ops.bdm, operator), **options)


def test_extrude_options():
    for options, expected in (
            (dict(value=1.0), 12.0), (dict(value=-0.5), 6.0),
            (dict(value=0.5, side="SYMMETRIC"), 10.0),
            (dict(value=1.0, side="BOTH", distance2=0.5), 12.0),
            (dict(value=1.0, draft=math.radians(45)), 8 + (4 + 16 + 8) / 3)):
        reset()
        box = add()
        check(top(box, **options) == {"FINISHED"}, f"extrude {options}")
        near(volume(box), expected, "extruded volume")
    reset()
    box = add()
    check(top(box, value=1.0, mode="NEW") == {"FINISHED"}, "extrude as a new body")
    near(sum(volume(o) for o in bodies()), 12.0, "two bodies")
    check(len(bodies()) == 2, "the source is unchanged, one body added")


def test_extrude_to_object_with_transforms():
    reset()
    box = add()
    box.rotation_euler = (0, 0, 0.4)
    plate = add(at=(0, 0, 4), width=6, depth=6, height=1)
    check(top(box, to_object=plate.name) == {"FINISHED"}, "extrude to object")
    near(volume(box), 8 + 4 * 2.5, "reaches the plate")
    near(volume(plate), 36.0, "plate unchanged")
    reset()
    box = add()
    small = add(at=(0, 0, 4), width=1, depth=1, height=1)
    check(top(box, to_object=small.name) == {"CANCELLED"}, "too small target refused")
    near(volume(box), 8.0, "geometry untouched after a failure")


def test_push_pull_and_regions():
    reset()
    box = add()
    check(top(box, "push_pull", value=1.0) == {"FINISHED"}, "pull")
    near(volume(box), 12.0, "pulled")
    check(top(box, "push_pull", value=-2.0) == {"FINISHED"}, "push")
    near(volume(box), 4.0, "pushed")
    check(top(box, "push_pull", value=-5.0) == {"CANCELLED"}, "pushing through is refused")
    near(volume(box), 4.0, "untouched")

    # A sketch region on top of a box: pulling out adds, pushing in cuts.
    for value, expected in ((1.0, 9.0), (-1.0, 7.0)):
        reset()
        box = add()
        pick(box, "face", face_id(box, (0, 0, 1)))
        check(run(bpy.ops.bdm.plane, action="FACE") == {"FINISHED"}, "plane on the top face")
        select()
        check(run(bpy.ops.bdm.sketch, shape="RECT_CENTER", points="0,0;0.5,0.5")
              == {"FINISHED"}, "rectangle on the face")
        region = next(o for o in bpy.context.scene.objects if "bdm_regions" in o)
        pick(region, "face", 0)
        check(run(bpy.ops.bdm.push_pull, value=value) == {"FINISHED"}, f"region {value}")
        check(len(bodies()) == 1, "combined with the box, no new body")
        near(volume(bodies()[0]), expected, "region push/pull")


def test_revolve():
    reset()
    check(run(bpy.ops.bdm.sketch, shape="RECT_CORNER", points="1,-0.5;2,0.5")
          == {"FINISHED"}, "profile")
    region = next(o for o in bpy.context.scene.objects if "bdm_regions" in o)
    pick(region, "face", 0)
    check(run(bpy.ops.bdm.revolve, axis="Y") == {"FINISHED"}, "full revolve")
    near(volume(bodies()[0]), 3 * math.pi, "ring volume")
    reset()
    run(bpy.ops.bdm.sketch, shape="RECT_CORNER", points="1,-0.5;2,0.5")
    region = next(o for o in bpy.context.scene.objects if "bdm_regions" in o)
    pick(region, "face", 0)
    check(run(bpy.ops.bdm.revolve, axis="CUSTOM", axis_origin=(0, 0, 0),
              axis_direction=(0, 1, 0), value=math.pi / 2) == {"FINISHED"}, "custom axis")
    near(volume(bodies()[0]), 0.75 * math.pi, "quarter ring")
    pick(region, "face", 0)
    check(run(bpy.ops.bdm.revolve, axis="Z") == {"CANCELLED"}, "axis out of plane refused")
    # A straight edge of a body as the axis of its own face.
    reset()
    box = add()
    face = face_id(box, (0, 0, 1))
    topology = load("core.topology").Topology(shape(box))
    curves = load("core.curves")
    edge = next(i for i in range(topology.edge_count)
                if all(abs(p[0] - 1) < 1e-6 and abs(p[2] - 1) < 1e-6
                       for p in curves.ends(topology.edge(i))))
    pick(box, "face", face)
    load("interaction.state").ui.selection.pick(ref(box, "edge", edge), extend=True)
    check(run(bpy.ops.bdm.revolve, value=math.radians(90)) == {"FINISHED"},
          "revolve a face about an edge")
    check(volume(box) > 8.5 or len(bodies()) == 1, "the sweep was combined")


def test_boolean_fuzzy_and_keep():
    reset()
    a = add()
    b = add(at=(2.00005, 0, 0))
    select(a, b)
    check(run(bpy.ops.bdm.boolean, operation="UNION") == {"CANCELLED"}, "gap is reported")
    near(volume(a), 8.0, "untouched")
    select(a, b)
    check(run(bpy.ops.bdm.boolean, operation="UNION", fuzzy=1e-4) == {"FINISHED"}, "fuzzy retry")
    check(len(bodies()) == 1, "tool consumed")
    check(abs(volume(a) - 16.0) < 0.01, "merged")
    reset()
    a, b = add(), add(at=(1, 0, 0))
    select(a, b)
    check(run(bpy.ops.bdm.boolean, operation="INTERSECT", keep_tools=True) == {"FINISHED"}, "keep")
    near(volume(a), 4.0, "intersection")
    near(volume(b), 8.0, "tool kept")


def test_slice_cut_imprint():
    reset()
    a, b = add(), add(at=(1, 0, 0))
    select(a, b)
    check(run(bpy.ops.bdm.slice) == {"FINISHED"}, "slice")
    check(len(bodies()) == 2, "two pieces, cutter removed")
    near(sum(volume(o) for o in bodies()), 8.0, "material kept")

    reset()
    a = add()
    select(a)
    check(run(bpy.ops.bdm.cut, value=0.5) == {"FINISHED"}, "cut with the plane")
    check(sorted(round(volume(o), 3) for o in bodies()) == [2.0, 6.0], "plane pieces")
    reset()
    a = add(at=(3, 0, 0))
    a.rotation_euler = (0, 0, 0.5)
    bpy.context.view_layer.update()
    check(run(bpy.ops.bdm.sketch, shape="CIRCLE", points="3,0;3.5,0") == {"FINISHED"}, "circle")
    circle = bodies("wire")[0]
    select(a, circle)
    check(run(bpy.ops.bdm.imprint) == {"FINISHED"}, "imprint a circle")
    near(volume(a), 8.0, "imprint keeps the volume")
    check(load("core.topology").Topology(shape(a)).face_count == 8, "faces were divided")
    disc = face_id(a, (0, 0, 1), smallest=True)
    pick(a, "face", disc)
    check(run(bpy.ops.bdm.push_pull, value=-0.5) == {"FINISHED"}, "push the imprinted disc")
    near(volume(a), 8 - math.pi * 0.125, "pocket")
    select(a, circle)
    check(run(bpy.ops.bdm.cut) == {"FINISHED"}, "cut with the circle")
    check(len(bodies()) == 2, "core and rest")


def test_undo_and_persistence_of_new_bodies():
    reset()
    a = add()
    bpy.ops.ed.undo_push(message="box")
    name = a.name
    select(a)
    check(bpy.ops.bdm.cut("EXEC_DEFAULT", True, value=0.25) == {"FINISHED"}, "cut")
    check(len(bodies()) == 2, "two bodies")
    ids = {o["bdm_body_id"] for o in bodies()}
    check(len(ids) == 2, "pieces have their own ids")
    bpy.ops.ed.undo()
    check(len(bodies()) == 1, "one undo step removes the piece")
    near(volume(bpy.data.objects[name]), 8.0, "and restores the solid")


def test_regions_return_for_an_identical_sketch():
    reset()
    for attempt in (1, 2):
        run(bpy.ops.bdm.sketch, shape="RECT_CORNER", points="0,0;1,1")
        check(any("bdm_regions" in o for o in bpy.context.scene.objects),
              f"region face exists (sketch {attempt})")
        for obj in list(bpy.data.objects):  # as the outliner would delete them
            bpy.data.objects.remove(obj)


def test_placed_primitive_properties():
    reset()
    check(bpy.ops.bdm.add_box(width=1, depth=2, height=3, placed=True, origin=(1, 2, 3),
                              rotation=(math.pi / 2, 0, 0)) == {"FINISHED"}, "placed box")
    box = bodies()[0]
    check((box.location - Vector((1, 2, 3))).length < 1e-6, "at the given centre")
    check(abs(box.rotation_euler.x - math.pi / 2) < 1e-6, "with the given rotation")


def main():
    addon_utils.enable(MODULE, default_set=True, handle_error=None)
    bpy.context.view_layer.update()
    test_extrude_options()
    test_extrude_to_object_with_transforms()
    test_push_pull_and_regions()
    test_revolve()
    test_boolean_fuzzy_and_keep()
    test_slice_cut_imprint()
    test_undo_and_persistence_of_new_bodies()
    test_regions_return_for_an_identical_sketch()
    test_placed_primitive_properties()


try:
    main()
except Exception:
    text = traceback.format_exc()
    print(text)
    message = text[-1500:].replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::error title=Blender solids test::{message}")
    raise
