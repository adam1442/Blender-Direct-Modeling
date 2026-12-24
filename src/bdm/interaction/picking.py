# SPDX-License-Identifier: GPL-3.0-or-later
"""Pick bodies, faces, edges and vertices through the mesh id attributes."""

import bpy
from bpy_extras import view3d_utils

from ..bridge import document
from ..core.selection import Ref
from . import pick_math
from .state import ui

RADIUS = 14.0  # pixels at UI scale 1


def bodies(context):
    return [o for o in context.visible_objects if document.has_shape(o)]


def stamp(obj):
    return obj.data.get(document.MESH_HASH, "")


def body_id(obj):
    return obj.get(document.PROP_ID, "")


def selected_refs(context, kind):
    """``[(obj, [ids])]`` of the currently valid sub-element selection."""
    objects = {body_id(o): o for o in bodies(context)}
    valid = ui.selection.valid({key: stamp(o) for key, o in objects.items()})
    result = []
    for key, refs in valid.items():
        ids = [index for ref_kind, index in refs if ref_kind == kind]
        if ids:
            result.append((objects[key], ids))
    return result


def _ray(region, rv3d, coord):
    return (
        view3d_utils.region_2d_to_origin_3d(region, rv3d, coord),
        view3d_utils.region_2d_to_vector_3d(region, rv3d, coord),
    )


def _cast(context, region, rv3d, coord):
    origin, direction = _ray(region, rv3d, coord)
    if not rv3d.is_perspective:  # the origin may lie inside the scene
        origin = origin - direction * 10000.0
    hit, location, _, index, obj, _ = context.scene.ray_cast(
        context.evaluated_depsgraph_get(), origin, direction
    )
    return (obj.original, index, (location - origin).length, origin) if hit else None


def _visible(context, region, rv3d, coord, point):
    hit = _cast(context, region, rv3d, coord)
    if hit is None:
        return True
    distance = (point - hit[3]).length
    return distance <= hit[2] + max(distance * 2e-3, 1e-4)


def _value(mesh, name, index):
    attribute = mesh.attributes.get(name)
    if attribute is None or index >= len(attribute.data):
        return -1
    return attribute.data[index].value


def _sub_element(context, region, rv3d, coord, kind, radius):
    """Nearest visible B-rep vertex or edge as (obj, id), else (None, -1)."""
    candidates = []
    for obj in bodies(context):
        mesh, matrix = obj.data, obj.matrix_world
        world = [matrix @ v.co for v in mesh.vertices]
        screen = [view3d_utils.location_3d_to_region_2d(region, rv3d, p) for p in world]
        if kind == "vertex":
            attribute = mesh.attributes.get(document.ATTR_VERTEX)
            if attribute is None:
                continue
            for index, item in enumerate(attribute.data):
                if item.value >= 0 and screen[index] is not None:
                    candidates.append((screen[index], (obj, item.value, world[index])))
        else:
            attribute = mesh.attributes.get(document.ATTR_EDGE)
            if attribute is None:
                continue
            for edge, item in zip(mesh.edges, attribute.data):
                a, b = edge.vertices
                if item.value >= 0 and screen[a] is not None and screen[b] is not None:
                    candidates.append(
                        (screen[a], screen[b], (obj, item.value, world[a], world[b]))
                    )
    if kind == "vertex":
        for obj, index, point in pick_math.nearest_points(coord, candidates, radius)[:8]:
            screen = view3d_utils.location_3d_to_region_2d(region, rv3d, point)
            if _visible(context, region, rv3d, screen, point):
                return obj, index
    else:
        for t, (obj, index, a, b) in pick_math.nearest_segments(coord, candidates, radius)[:8]:
            point = a.lerp(b, min(0.98, max(0.02, t)))
            screen = view3d_utils.location_3d_to_region_2d(region, rv3d, point)
            if screen is not None and _visible(context, region, rv3d, screen, point):
                return obj, index
    return None, -1


def pick(context, region, rv3d, coord, extend, ui_scale=1.0):
    """Apply one click to the object and sub-element selection."""
    mode = ui.selection.mode
    obj, index = None, -1
    if mode in ("VERTEX", "EDGE"):
        obj, index = _sub_element(context, region, rv3d, coord, mode.lower(), RADIUS * ui_scale)
    else:
        hit = _cast(context, region, rv3d, coord)
        if hit:
            obj = hit[0]
            if mode == "FACE" and document.has_shape(obj):
                index = _value(obj.data, document.ATTR_FACE, hit[1])
    ref = None
    if obj is not None and index >= 0:
        ref = Ref(body_id(obj), mode.lower(), index, stamp(obj))
    ui.selection.pick(ref, extend)
    _select_objects(context, obj, extend, mode, ref)
    return obj, ref


def _select_objects(context, obj, extend, mode, ref):
    before = (context.view_layer.objects.active, set(context.selected_objects))
    if mode == "BODY":
        if not extend:
            for other in context.selected_objects:
                other.select_set(False)
        if obj is not None:
            toggle_off = extend and obj.select_get() and context.view_layer.objects.active == obj
            obj.select_set(not toggle_off)
            context.view_layer.objects.active = obj
    else:
        # Objects owning a selected sub-element are the selected objects.
        owners = {r.body for r in ui.selection.refs()}
        for other in bodies(context):
            other.select_set(body_id(other) in owners)
        if obj is not None and ref in ui.selection.refs():
            context.view_layer.objects.active = obj
    after = (context.view_layer.objects.active, set(context.selected_objects))
    if before != after and not bpy.app.background:
        bpy.ops.ed.undo_push(message="Select")
