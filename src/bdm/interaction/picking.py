# SPDX-License-Identifier: GPL-3.0-or-later
"""Pick and select bodies, faces, edges and vertices.

Vertices and edges are found by screen-space tolerance, faces and bodies by BVH
ray casting. Sub-element selection lives in ``ui.selection`` (never in Blender
edit mode); body selection is Blender's object selection.
"""

import bpy
import numpy as np

from ..bridge import document
from ..core import chains
from ..core.errors import KernelError
from ..core.selection import Ref
from . import pick_math, scene_cache
from .state import ui

RADIUS = 12.0  # pixels at UI scale 1
_MAX_SAMPLES = 6  # visibility rays per element in box selection


def bodies(context):
    return [o for o in context.visible_objects if document.has_shape(o)]


def stamp(obj):
    return obj.data.get(document.MESH_HASH, "")


def body_id(obj):
    return obj.get(document.PROP_ID, "")


def body_by_id(context, wanted):
    return next((o for o in bodies(context) if body_id(o) == wanted), None)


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


def _nearest_sub(objects, region, rv3d, coord, kind, radius, through=None):
    """Nearest visible B-rep vertex or edge as (obj, id, distance) or None."""
    candidates = []
    mouse = np.array(coord, dtype=np.float64)
    for obj in objects:
        if "bdm_regions" in obj:  # their edges lie on the curves, which must win
            continue
        data = scene_cache.geometry(obj)
        screen, valid = scene_cache.project(region, rv3d, data.co, obj.matrix_world)
        if kind == "vertex":
            indices = np.nonzero((data.vertex_ids >= 0) & valid)[0]
            delta = screen[indices] - mouse
            distance = np.hypot(delta[:, 0], delta[:, 1])
            for i in np.nonzero(distance <= radius)[0]:
                candidates.append((distance[i], obj, int(data.vertex_ids[indices[i]]),
                                   data.co[indices[i]]))
        else:
            a, b = data.edges[:, 0], data.edges[:, 1]
            rows = np.nonzero((data.edge_ids >= 0) & valid[a] & valid[b])[0]
            start, step = screen[a[rows]], screen[b[rows]] - screen[a[rows]]
            length = (step * step).sum(axis=1)
            t = ((mouse - start) * step).sum(axis=1) / np.where(length > 0, length, 1.0)
            t = np.clip(t, 0.0, 1.0)
            delta = mouse - start - step * t[:, None]
            distance = np.hypot(delta[:, 0], delta[:, 1])
            for i in np.nonzero(distance <= radius)[0]:
                row = rows[i]
                s = min(0.98, max(0.02, t[i]))
                point = data.co[a[row]] * (1 - s) + data.co[b[row]] * s
                candidates.append((distance[i], obj, int(data.edge_ids[row]), point))
    candidates.sort(key=lambda item: item[0])
    through = ui.through if through is None else through
    for distance, obj, index, local in candidates[:16]:
        if through or scene_cache.visible(
                objects, region, rv3d, scene_cache.world(local[None], obj.matrix_world)[0]):
            return obj, index, float(distance)
    return None


def under_mouse(context, region, rv3d, coord, ui_scale=1.0, mode=None):
    """``(obj, sub id)`` under ``coord``; sub id is -1 for a body. (None, -1) if nothing."""
    mode = mode or ui.selection.mode
    objects = bodies(context)
    radius = RADIUS * ui_scale
    if mode in ("VERTEX", "EDGE"):
        found = _nearest_sub(objects, region, rv3d, coord, mode.lower(), radius)
        return (found[0], found[1]) if found else (None, -1)
    origin, direction = scene_cache.ray(region, rv3d, coord)
    hit = scene_cache.cast(objects, origin, direction)
    if mode == "FACE":
        if hit is None:
            return None, -1
        index = int(scene_cache.geometry(hit[0]).tri_face[hit[1]])
        return (hit[0], index) if index >= 0 else (None, -1)
    # Bodies. Curves have no surface, so they are picked like edges.
    wires = [o for o in objects if not len(scene_cache.geometry(o).tris)]
    near = _nearest_sub(wires, region, rv3d, coord, "edge", radius)
    if near:
        return near[0], -1
    others = context.scene.ray_cast(context.evaluated_depsgraph_get(), origin, direction)
    if others[0] and not document.has_shape(others[4].original):
        distance = (others[1] - origin).length
        if hit is None or distance < hit[3]:
            return others[4].original, -1
    return (hit[0], -1) if hit else (None, -1)


def _ref(obj, mode, index):
    return Ref(body_id(obj), mode.lower(), index, stamp(obj))


def pick(context, region, rv3d, coord, extend, ui_scale=1.0):
    """Apply one click to the object and sub-element selection."""
    mode = ui.selection.mode
    obj, index = under_mouse(context, region, rv3d, coord, ui_scale)
    ref = _ref(obj, mode, index) if obj is not None and index >= 0 else None
    before = _object_state(context)
    ui.selection.pick(ref, extend)
    if mode == "BODY":
        if not extend:
            _deselect_objects(context)
        if obj is not None:
            toggle_off = extend and obj.select_get() and context.view_layer.objects.active == obj
            obj.select_set(not toggle_off)
            context.view_layer.objects.active = obj
    else:
        _sync_owners(context, obj if ref in ui.selection.refs() else None)
    _push_undo(context, before)
    return obj, ref


def pick_chain(context, region, rv3d, coord, extend, ui_scale=1.0):
    """Double-click: tangent edge chain (else loop) or smooth face region."""
    mode = ui.selection.mode
    if mode not in ("EDGE", "FACE"):
        return ()
    obj, index = under_mouse(context, region, rv3d, coord, ui_scale)
    if obj is None or index < 0:
        return ()
    try:
        shape = document.get_shape(obj)
        finder = chains.chain_or_loop if mode == "EDGE" else chains.tangent_faces
        ids = finder(shape, index)
    except KernelError as exc:
        ui.say(str(exc), True)
        return ()
    before = _object_state(context)
    ui.selection.select([_ref(obj, mode, i) for i in ids], extend)
    _sync_owners(context, obj)
    _push_undo(context, before)
    return tuple(ids)


def _inside(data, screen, valid, polygon, crossing, kind, index):
    """Is one element in the region? Returns sample vertex groups or None."""
    if kind == "face":
        groups = data.tris[data.tri_face == index]
    elif kind == "edge":
        groups = data.edges[data.edge_ids == index]
    elif kind == "vertex":
        groups = np.nonzero(data.vertex_ids == index)[0][:, None]
    else:  # whole body
        groups = data.tris if len(data.tris) else data.edges
    if not len(groups):
        return None
    used, local = np.unique(groups, return_inverse=True)
    if not valid[used].all():
        return None
    points = screen[used]
    low, high = np.min(polygon, axis=0), np.max(polygon, axis=0)
    if (points.max(axis=0) < low).any() or (points.min(axis=0) > high).any():
        return None  # cheap rejection
    local = local.reshape(groups.shape).tolist()
    size = groups.shape[1]
    found = pick_math.in_region(
        polygon, points.tolist(), local if size == 2 else (), local if size == 3 else (), crossing)
    return groups if found else None


def _seen(objects, region, rv3d, obj, data, screen, polygon, groups):
    """Is any sample of the element inside the region and unhidden?"""
    centers = data.co[groups].mean(axis=1)
    inside = screen[groups].mean(axis=1)
    order = [i for i in range(len(groups))
             if pick_math.point_in_polygon(inside[i], polygon)] or range(len(groups))
    order = list(order)
    step = max(1, len(order) // _MAX_SAMPLES)
    points = scene_cache.world(centers[order[::step]], obj.matrix_world)
    return any(scene_cache.visible(objects, region, rv3d, p) for p in points)


def in_region(context, region, rv3d, polygon, crossing, mode=None):
    """``[(obj, sub id)]`` inside a box or lasso (sub id -1 for bodies)."""
    mode = mode or ui.selection.mode
    objects = bodies(context)
    polygon = tuple(tuple(map(float, p)) for p in polygon)
    result = []
    for obj in objects:
        if mode in ("EDGE", "VERTEX") and "bdm_regions" in obj:
            continue
        data = scene_cache.geometry(obj)
        screen, valid = scene_cache.project(region, rv3d, data.co, obj.matrix_world)
        if mode == "BODY":
            ids = [-1]
        else:
            source = {"FACE": data.tri_face, "EDGE": data.edge_ids, "VERTEX": data.vertex_ids}[mode]
            ids = [int(i) for i in np.unique(source) if i >= 0]
        for index in ids:
            kind = "body" if index < 0 else mode.lower()
            groups = _inside(data, screen, valid, polygon, crossing, kind, index)
            if groups is None:
                continue
            if mode != "BODY" and not ui.through and not _seen(
                    objects, region, rv3d, obj, data, screen, polygon, groups):
                continue
            result.append((obj, index))
    return result


def select_region(context, region, rv3d, polygon, crossing, extend):
    mode = ui.selection.mode
    found = in_region(context, region, rv3d, polygon, crossing)
    before = _object_state(context)
    if mode == "BODY":
        ui.selection.clear()
        if not extend:
            _deselect_objects(context)
        for obj, _ in found:
            obj.select_set(True)
        if found:
            context.view_layer.objects.active = found[-1][0]
    else:
        ui.selection.select([_ref(obj, mode, i) for obj, i in found], extend)
        _sync_owners(context, found[-1][0] if found else None)
    _push_undo(context, before)
    return found


def select_all(context):
    mode = ui.selection.mode
    before = _object_state(context)
    if mode == "BODY":
        for obj in context.visible_objects:
            obj.select_set(True)
    else:
        refs = []
        attribute = {"FACE": "tri_face", "EDGE": "edge_ids", "VERTEX": "vertex_ids"}[mode]
        for obj in bodies(context):
            ids = np.unique(getattr(scene_cache.geometry(obj), attribute))
            refs += [_ref(obj, mode, int(i)) for i in ids if i >= 0]
        ui.selection.select(refs)
        _sync_owners(context, None)
    _push_undo(context, before)


def deselect_all(context):
    before = _object_state(context)
    ui.selection.clear()
    _deselect_objects(context)
    _push_undo(context, before)


def _object_state(context):
    return (context.view_layer.objects.active, set(context.selected_objects))


def _deselect_objects(context):
    for other in list(context.selected_objects):
        other.select_set(False)


def _sync_owners(context, active):
    """Objects owning a selected sub-element are the selected objects."""
    owners = {r.body for r in ui.selection.refs()}
    for other in bodies(context):
        other.select_set(body_id(other) in owners)
    if active is not None:
        context.view_layer.objects.active = active


def _push_undo(context, before):
    if before != _object_state(context) and not bpy.app.background:
        bpy.ops.ed.undo_push(message="Select")
