"""Phase 1 checks inside headless Blender with the extension installed.

blender --background --python-exit-code 1 --python tests/blender/persistence.py
"""

import importlib
import os
import tempfile
import traceback

import bpy

MODULE = "bl_ext.user_default.blender_direct_modeling"


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("OK:", message)


def load(name):
    return importlib.import_module(f"{MODULE}.{name}")


def volume_of(obj):
    return load("core.measure").volume(load("bridge.document").get_shape(obj))


def close(a, b):
    return abs(a - b) <= 1e-4 * max(abs(b), 1.0)


def activate(obj):
    for other in bpy.context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def main():
    document = load("bridge.document")
    sync = load("bridge.sync")

    for name in ("box", "cylinder", "sphere", "cone", "torus"):
        check(getattr(bpy.ops.bdm, f"add_{name}")() == {"FINISHED"}, f"add_{name} runs")
        obj = bpy.context.view_layer.objects.active
        check(not obj.data.validate(), f"{name}: mesh needs no corrections")
        check(obj.data.has_custom_normals, f"{name}: exact normals are set")
        check(bool(obj["bdm_body_id"]) and obj["bdm_kind"] == "solid", f"{name}: body data")
        check(not document.is_stale(obj), f"{name}: mesh matches the B-rep")

    original = bpy.data.objects["Box"]
    before = volume_of(original)

    # Duplicate with copied mesh (Shift+D) and with shared mesh (Alt+D).
    full = original.copy()
    full.data = original.data.copy()
    linked = original.copy()
    for copy in (full, linked):
        bpy.context.scene.collection.objects.link(copy)
    bpy.context.view_layer.update()
    if full["bdm_body_id"] == original["bdm_body_id"]:
        print("::warning::depsgraph handler did not fire on view_layer.update()")
        sync.ensure_unique_ids()
    ids = {o["bdm_body_id"] for o in (original, full, linked)}
    check(len(ids) == 3, "duplicates get their own body ids")
    check(linked.data != original.data, "linked duplicate gets its own mesh")

    box = load("core.primitives").make_box(1, 1, 1)
    document.set_shape(full, box)
    check(close(volume_of(full), 1.0), "duplicate can be edited")
    check(close(volume_of(original), before), "original is unaffected by the edit")

    original.data["bdm_hash"] = "stale"
    sync.refresh()
    check(not document.is_stale(original), "stale mesh is rebuilt")

    activate(linked)
    linked.scale = (1.0, 2.0, 3.0)
    check(bpy.ops.bdm.apply_scale() == {"FINISHED"}, "apply_scale runs")
    check(close(volume_of(linked), before * 6), "scale is baked into the B-rep")
    check(tuple(linked.scale) == (1.0, 1.0, 1.0), "object scale is reset")
    check(bpy.ops.bdm.rebuild() == {"FINISHED"}, "rebuild runs")

    expected = {o.name: (o["bdm_body_id"], volume_of(o))
                for o in bpy.data.objects if "bdm_brep" in o}
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "phase1.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)
        for name, (body_id, volume) in expected.items():
            obj = bpy.data.objects[name]
            check(obj["bdm_body_id"] == body_id, f"{name}: id survives reload")
            check(close(volume_of(obj), volume), f"{name}: B-rep survives reload")
        undo_redo()

    print("PERSISTENCE TEST PASSED")


def undo_redo():
    """One operator call must be exactly one undo step."""
    try:
        bpy.ops.ed.undo_push(message="base")
    except RuntimeError as exc:
        print(f"::warning title=Undo untested::no undo stack in background mode: {exc}")
        return
    names = set(bpy.data.objects.keys())
    # 'EXEC_DEFAULT', True asks Blender to push an undo step, as the UI does.
    bpy.ops.bdm.add_box("EXEC_DEFAULT", True, width=3.0, depth=1.0, height=1.0)
    added = set(bpy.data.objects.keys()) - names
    check(len(added) == 1, "one body added")
    name = added.pop()
    try:
        bpy.ops.ed.undo()
    except RuntimeError as exc:
        print(f"::warning title=Undo untested::undo unavailable in background mode: {exc}")
        return
    check(name not in bpy.data.objects, "one undo removes the new body")
    bpy.ops.ed.redo()
    check(name in bpy.data.objects, "redo restores it")
    obj = bpy.data.objects[name]
    check(close(volume_of(obj), 3.0), "redone body has its B-rep")
    check(not load("bridge.document").is_stale(obj), "redone mesh matches the B-rep")


try:
    main()
except BaseException:
    detail = traceback.format_exc()[-1500:]
    print("::error title=Blender persistence test::" + detail.replace("%", "%25").replace("\n", "%0A"))
    raise
