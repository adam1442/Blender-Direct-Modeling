"""Blender's own tools (duplicate, apply, append, edit mode) against BDM bodies.

blender --background --python-exit-code 1 --python tests/blender/native_tools.py
"""

import importlib
import os
import tempfile
import traceback
from collections import Counter

import addon_utils
import bpy
from mathutils import Vector

MODULE = "bl_ext.user_default.blender_direct_modeling"


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("OK:", message)


def load(name):
    return importlib.import_module(f"{MODULE}.{name}")


def close(a, b):
    return abs(a - b) <= 1e-3 * max(abs(b), 1.0)


def brep_volume(name):
    document = load("bridge.document")
    return load("core.measure").volume(document.get_shape(bpy.data.objects[name]))


def mesh_volume(obj, world=False):
    """Signed volume; positive only if the triangles face outward."""
    matrix = obj.matrix_world if world else None
    points = [matrix @ v.co if world else Vector(v.co) for v in obj.data.vertices]
    total = 0.0
    for polygon in obj.data.polygons:
        a, b, c = (points[i] for i in polygon.vertices)
        total += a.dot(b.cross(c)) / 6.0
    return total


def brep_bounds(name):
    document = load("bridge.document")
    shape = document.get_shape(bpy.data.objects[name])
    points = load("core.tessellate").tessellate(shape).vertices
    return [f(p[i] for p in points) for f in (min, max) for i in range(3)]


def world_bounds(name):
    obj = bpy.data.objects[name]
    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return [f(p[i] for p in points) for f in (min, max) for i in range(3)]


def same(a, b):
    return all(abs(x - y) < 1e-4 for x, y in zip(a, b))


def select_only(name):
    for other in bpy.context.selected_objects:
        other.select_set(False)
    obj = bpy.data.objects[name]
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return obj


def add(operator, **options):
    """Run an add operator with an undo step and return the new object's name."""
    names = set(bpy.data.objects.keys())
    check(getattr(bpy.ops.bdm, operator)("EXEC_DEFAULT", True, **options) == {"FINISHED"},
          f"{operator} runs")
    return (set(bpy.data.objects.keys()) - names).pop()


def body_id(name):
    return bpy.data.objects[name]["bdm_body_id"]


def test_meshes():
    for operator in ("add_box", "add_cylinder", "add_sphere", "add_cone", "add_torus"):
        name = add(operator)
        obj = bpy.data.objects[name]
        uses = Counter(key for polygon in obj.data.polygons for key in polygon.edge_keys)
        check(set(uses.values()) == {2}, f"{name}: watertight")
        ratio = mesh_volume(obj) / brep_volume(name)
        check(0.97 < ratio <= 1.0001, f"{name}: faces point outward ({ratio:.4f})")
        bpy.data.objects.remove(obj)


def test_duplicate():
    for linked in (False, True):
        source = add("add_box", width=2.0, depth=2.0, height=2.0)
        select_only(source)
        names = set(bpy.data.objects.keys())
        bpy.ops.object.duplicate("EXEC_DEFAULT", True, linked=linked)
        copy = (set(bpy.data.objects.keys()) - names).pop()
        bpy.context.view_layer.update()
        label = "Alt+D" if linked else "Shift+D"
        check(body_id(copy) != body_id(source), f"{label}: new body id")
        check(bpy.data.objects[copy].data != bpy.data.objects[source].data,
              f"{label}: own mesh")
        ids = body_id(source), body_id(copy)
        bpy.ops.ed.undo()
        check(copy not in bpy.data.objects, f"{label}: one undo removes the copy")
        bpy.ops.ed.redo()
        check((body_id(source), body_id(copy)) == ids, f"{label}: redo keeps both ids")


def test_delete_and_add_in_one_step():
    source = add("add_box")
    other = add("add_box")
    bpy.context.view_layer.update()
    copy = bpy.data.objects[source].copy()
    copy.data = copy.data.copy()
    bpy.data.objects.remove(bpy.data.objects[other])
    bpy.context.scene.collection.objects.link(copy)
    bpy.context.view_layer.update()
    check(copy["bdm_body_id"] != body_id(source), "copy detected when object count is unchanged")


def test_apply_transform():
    name = add("add_box", width=2.0, depth=3.0, height=4.0)
    obj = select_only(name)
    obj.location = (5.0, -1.0, 2.0)
    obj.rotation_euler = (0.3, 0.6, 0.9)
    obj.scale = (1.0, 2.0, 0.5)
    bpy.context.view_layer.update()
    expected = world_bounds(name)
    bpy.ops.ed.undo_push(message="posed")
    text = obj["bdm_brep"]

    bpy.ops.object.transform_apply("EXEC_DEFAULT", True, location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()
    obj = bpy.data.objects[name]
    check(obj["bdm_brep"] != text, "Apply Transforms reaches the B-rep")
    check(close(brep_volume(name), 24.0), "applied B-rep volume")
    check(same(brep_bounds(name), expected), "applied B-rep is where the mesh was")
    check(mesh_volume(obj) > 0, "applied mesh faces outward")

    bpy.ops.ed.undo()
    obj = bpy.data.objects[name]
    check(obj["bdm_brep"] == text and same(obj.scale, (1.0, 2.0, 0.5)), "one undo reverts Apply")
    bpy.ops.ed.redo()
    check(same(brep_bounds(name), expected), "redo re-applies to the B-rep")
    check(same(world_bounds(name), expected), "redo keeps the mesh in place")

    obj = bpy.data.objects[name]
    obj.scale = (-1.0, 1.0, 1.0)
    select_only(name)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.context.view_layer.update()
    obj = bpy.data.objects[name]
    check(close(brep_volume(name), 24.0), "mirrored apply keeps positive volume")
    check(mesh_volume(obj) > 0, "mirrored mesh faces outward")


def test_edit_mode():
    name = add("add_box", width=2.0, depth=2.0, height=2.0)
    obj = select_only(name)
    text = obj["bdm_brep"]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    check(obj["bdm_brep"] == text and not obj.data.get("bdm_edited"),
          "entering Edit Mode without changes changes nothing")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.data.vertices[0].co.x += 5.0
    obj.data.update()
    bpy.context.view_layer.update()
    check(obj["bdm_brep"] == text, "a free mesh edit does not change the B-rep")
    check(bool(obj.data.get("bdm_edited")), "a free mesh edit is flagged")
    check(bpy.ops.bdm.rebuild() == {"FINISHED"}, "rebuild runs")
    check(close(mesh_volume(obj), 8.0) and not obj.data.get("bdm_edited"),
          "Rebuild Mesh restores the exact geometry")


def test_units():
    bpy.context.scene.unit_settings.scale_length = 0.001
    name = add("add_box", width=2.0, depth=3.0, height=4.0)
    check(close(brep_volume(name), 24.0), "B-rep uses Blender units at any scene unit scale")
    bpy.context.scene.unit_settings.scale_length = 1.0


def test_append():
    document = load("bridge.document")
    name = add("add_box")
    identifier = body_id(name)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "library.blend")
        bpy.data.libraries.write(path, {bpy.data.objects[name]})
        names = set(bpy.data.objects.keys())
        bpy.ops.wm.append(directory=path + "/Object/", filename=name)
        appended = (set(bpy.data.objects.keys()) - names).pop()
        bpy.context.view_layer.update()
    check(body_id(appended) != identifier and body_id(name) == identifier,
          "appended copy gets a new id, the original keeps its own")
    check(not document.is_stale(bpy.data.objects[appended]), "appended mesh matches its B-rep")


def test_disable_enable():
    name = add("add_box")
    text = bpy.data.objects[name]["bdm_brep"]
    addon_utils.disable(MODULE, default_set=False)
    check(not any("_on_depsgraph" in f.__name__ for f in bpy.app.handlers.depsgraph_update_post),
          "disabling removes the handlers")
    addon_utils.enable(MODULE, default_set=False)
    check(bpy.data.objects[name]["bdm_brep"] == text, "re-enabling keeps the data")
    add("add_box")


class RecordingLayout:
    """Stands in for UILayout, which only exists while Blender draws a window."""

    def __init__(self, log):
        self.log, self.enabled = log, True

    def box(self):
        return RecordingLayout(self.log)

    row = box

    def label(self, **options):
        self.log.append(("label", options))

    def prop(self, data, name):
        self.log.append(("prop", getattr(data, name)))

    def operator(self, idname, **options):
        self.log.append(("operator", idname, options))


def test_panel():
    log = []
    panel = load("ui.panel").BDM_PT_toolbar
    fake = type("Fake", (), {"layout": RecordingLayout(log)})()
    add("add_box")
    panel.draw(fake, bpy.context)
    buttons = [entry for entry in log if entry[0] == "operator"]
    tools = load("tools.registry").all_tools()
    check(len(buttons) == len(tools) == 7, "panel shows one button per registered tool")
    icons = bpy.types.UILayout.bl_rna.functions["operator"].parameters["icon"].enum_items
    for _, idname, options in buttons:
        group, name = idname.split(".")
        check(hasattr(bpy.types, f"{group.upper()}_OT_{name}") and options["icon"] in icons,
              f"button {idname} has a registered operator and a real icon")


def main():
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.ed.undo_push(message="base")
    test_panel()
    test_meshes()
    test_duplicate()
    test_delete_and_add_in_one_step()
    test_apply_transform()
    test_edit_mode()
    test_units()
    test_append()
    test_disable_enable()
    print("NATIVE TOOLS TEST PASSED")


try:
    main()
except BaseException:
    detail = traceback.format_exc()[-1500:]
    print("::error title=Blender native tools test::" + detail.replace("%", "%25").replace("\n", "%0A"))
    raise
