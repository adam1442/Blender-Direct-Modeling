"""Runs inside headless Blender with the built extension installed and enabled.

blender --background --python-exit-code 1 --python tests/blender/smoke.py
"""

import importlib
import math
import os
import sys
import tempfile
import traceback
from collections import Counter

import bpy

MODULE = "bl_ext.user_default.blender_direct_modeling"


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("OK:", message)


def load(name):
    return importlib.import_module(f"{MODULE}.{name}")


def main():
    print("Blender", bpy.app.version_string, "Python", sys.version)
    check(MODULE in bpy.context.preferences.addons, "extension is enabled")

    import OCP

    profile = os.path.realpath(os.environ["BLENDER_USER_RESOURCES"])
    origin = os.path.realpath(OCP.__file__)
    check(
        os.path.normcase(origin).startswith(os.path.normcase(profile)),
        f"OCP comes from the bundled wheel ({origin})",
    )

    primitives = load("core.primitives")
    ops = load("core.ops")
    measure = load("core.measure")
    topology = load("core.topology")
    errors = load("core.errors")
    document = load("bridge.document")

    box = primitives.make_box(2, 3, 4)
    check(abs(measure.volume(box) - 24.0) < 1e-6, "box volume is 24")
    length = measure.edge_length(topology.Topology(box).edge(0))
    solid = ops.fillet_edges(box, [0], 0.5)
    expected = 24.0 - (1.0 - math.pi / 4.0) * 0.25 * length
    check(measure.is_valid(solid), "filleted box is valid")
    check(abs(measure.volume(solid) - expected) < 1e-5, "filleted volume is exact")

    obj = document.create_object(bpy.context, solid, "Filleted")
    mesh = obj.data
    check(not mesh.validate(), "Blender accepts the mesh without corrections")
    face_ids = {item.value for item in mesh.attributes["bdm_face_id"].data}
    check(face_ids == set(range(7)), "polygons map to all 7 B-rep faces")
    check(len(mesh.attributes["bdm_edge_id"].data) == len(mesh.edges), "edge id map")
    check(len(mesh.attributes["bdm_vertex_id"].data) == len(mesh.vertices), "vertex id map")
    uses = Counter(key for polygon in mesh.polygons for key in polygon.edge_keys)
    check(set(uses.values()) == {2}, "mesh is watertight")

    stored = obj["bdm_brep"]
    try:
        document.set_shape(obj, ops.fillet_edges(document.get_shape(obj), [0], 100.0))
    except errors.KernelError as exc:
        print("Expected failure:", exc)
    else:
        raise AssertionError("oversized fillet did not fail")
    check(obj["bdm_brep"] == stored, "failed operation left the object untouched")

    result = bpy.ops.bdm.add_box(width=1.0, depth=2.0, height=3.0)
    check(result == {"FINISHED"}, "bdm.add_box operator runs")
    name = bpy.context.view_layer.objects.active.name

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "roundtrip.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)
        reloaded = load("bridge.document").get_shape(bpy.data.objects[name])
        volume = load("core.measure").volume(reloaded)
        check(abs(volume - 6.0) < 1e-6, "B-rep survives save and load")

    print("SMOKE TEST PASSED")


try:
    main()
except BaseException:
    detail = traceback.format_exc()[-1500:]
    print("::error title=Blender smoke test::" + detail.replace("%", "%25").replace("\n", "%0A"))
    raise
