# SPDX-License-Identifier: GPL-3.0-or-later
"""Find the snap target under the mouse.

Point targets (endpoint, intersection, midpoint, center) are exact B-rep points.
Edge and face targets are found on the display mesh and then projected onto the
exact geometry. The grid is the world XY plane (or the view plane seen edge-on).
"""

import numpy as np
from bpy_extras import view3d_utils
from mathutils import Vector

from ..bridge import document, sketch
from ..core import planes, snap_points, transform
from ..core.cache import LruCache, content_hash
from ..core.errors import KernelError
from . import pick_math, picking, scene_cache, snap_math

_points = LruCache(64)
_shapes = LruCache(16)
_crossings = LruCache(64)
_POINT_KINDS = ("endpoint", "intersection", "midpoint", "center")


def _shape(obj):
    """Cached: snapping only queries shapes, and this runs on every mouse move."""
    return _shapes.get(content_hash(obj[document.PROP_BREP]), lambda: document.get_shape(obj))


def _local_points(obj):
    """``[(kind, local xyz)]`` cached by B-rep content."""
    return _points.get(content_hash(obj[document.PROP_BREP]),
                       lambda: snap_points.points(_shape(obj)))


def _world_shape(obj):
    matrix = obj.matrix_world
    linear = tuple(tuple(matrix[r][c] for c in range(3)) for r in range(3))
    return transform.apply_affine(_shape(obj), linear, tuple(matrix.translation))


def _key(obj):
    return (content_hash(obj[document.PROP_BREP]),
            tuple(round(v, 6) for row in obj.matrix_world for v in row))


def _intersections(first, second=None):
    def build():
        try:
            if second is None:
                return snap_points.intersections(_world_shape(first))
            return snap_points.intersections(_world_shape(first), _world_shape(second))
        except KernelError:
            return []

    return _crossings.get((_key(first), _key(second) if second else None), build)


def _near(region, rv3d, obj, mouse, radius):
    """Does the screen bounding box of a body come close to the mouse?"""
    data = scene_cache.geometry(obj)
    screen, valid = scene_cache.project(region, rv3d, data.co, obj.matrix_world)
    if not valid.any():
        return False
    screen = screen[valid]
    return bool((screen.min(axis=0) - radius <= mouse).all()
                and (screen.max(axis=0) + radius >= mouse).all())


def _point_candidates(objects, region, rv3d, mouse, kinds, radius):
    found = []
    near = [o for o in objects if _near(region, rv3d, o, mouse, radius)]
    for obj in near:
        matrix = obj.matrix_world
        found += [(kind, matrix @ Vector(p)) for kind, p in _local_points(obj) if kind in kinds]
    if "intersection" in kinds:
        for i, first in enumerate(near):
            # Edges of one solid only meet at its vertices; curves may cross themselves.
            if not len(scene_cache.geometry(first).tris):
                found += [("intersection", Vector(p)) for p in _intersections(first)]
            for second in near[i + 1:]:
                found += [("intersection", Vector(p)) for p in _intersections(first, second)]
    if not found:
        return []
    screen, valid = scene_cache.project(region, rv3d, np.array([p for _, p in found]))
    return [(kind, tuple(xy), point) for (kind, point), xy, ok in zip(found, screen, valid) if ok]


def _closest_exact(obj, kind, index, world_point):
    local = obj.matrix_world.inverted_safe() @ world_point
    try:
        exact = snap_points.closest_point(_shape(obj), kind, index, tuple(local))
    except (KernelError, RuntimeError):
        exact = None
    return obj.matrix_world @ Vector(exact) if exact else world_point


def _on_edge(objects, region, rv3d, mouse, radius, through):
    found = picking._nearest_sub(objects, region, rv3d, mouse, "edge", radius, through)
    if found is None:
        return None
    obj, index, _ = found
    data = scene_cache.geometry(obj)
    points = scene_cache.world(data.co, obj.matrix_world)
    screen, _ = scene_cache.project(region, rv3d, points)
    best = None
    for a, b in data.edges[data.edge_ids == index]:
        distance, t = pick_math.point_segment(mouse, screen[a], screen[b])
        if best is None or distance < best[0]:
            best = (distance, points[a] * (1 - t) + points[b] * t)
    return _closest_exact(obj, "edge", index, Vector(best[1]))


def _on_face(objects, region, rv3d, mouse):
    origin, direction = scene_cache.ray(region, rv3d, mouse)
    hit = scene_cache.cast(objects, origin, direction)
    if hit is None:
        return None
    index = int(scene_cache.geometry(hit[0]).tri_face[hit[1]])
    return _closest_exact(hit[0], "face", index, hit[2]) if index >= 0 else None


def grid_step_at(context, region, rv3d, point, ui_scale=1.0):
    """Grid spacing in Blender units for the zoom level at ``point``."""
    screen = view3d_utils.location_3d_to_region_2d(region, rv3d, point)
    if screen is None:
        return 1.0
    a = view3d_utils.region_2d_to_location_3d(region, rv3d, screen, point)
    b = view3d_utils.region_2d_to_location_3d(region, rv3d, (screen[0] + 100, screen[1]), point)
    units = context.scene.unit_settings
    scale = units.scale_length if units.system != "NONE" else 1.0
    return snap_math.grid_step((b - a).length / 100.0 * scale, 12.0 * ui_scale) / scale


def grid_point(context, region, rv3d, mouse, ui_scale=1.0):
    origin, direction = scene_cache.ray(region, rv3d, mouse)
    plane = sketch.active_plane(context.scene)
    if plane.id != "world-xy":
        return _plane_grid_point(context, region, rv3d, origin, direction, plane, ui_scale)
    axis = 2
    if abs(direction[2]) < 0.15:  # looking along the ground: use the facing plane
        axis = max((0, 1), key=lambda i: abs(direction[i]))
    if abs(direction[axis]) < 1e-6:
        return None
    t = -origin[axis] / direction[axis]
    if t < 0:
        return None
    point = origin + direction * t
    step = grid_step_at(context, region, rv3d, point, ui_scale)
    result = Vector([snap_math.round_to(c, step) for c in point])
    result[axis] = 0.0
    return result


def _plane_grid_point(context, region, rv3d, origin, direction, plane, ui_scale):
    facing = sum(d * n for d, n in zip(direction, plane.normal))
    if abs(facing) < 1e-3:
        return None
    t = sum((o - c) * n for o, c, n in zip(plane.origin, origin, plane.normal)) / facing
    point = origin + Vector(direction) * t
    step = grid_step_at(context, region, rv3d, point, ui_scale)
    u, v = planes.to_local(plane, tuple(point))
    return Vector(planes.to_world(plane, snap_math.round_to(u, step),
                                  snap_math.round_to(v, step)))


def find(context, region, rv3d, mouse, kinds, exclude=(), through=False, ui_scale=1.0):
    """``(kind, world Vector)`` of the best target, or None."""
    if not kinds:
        return None
    visible_bodies = [o for o in context.visible_objects
                      if document.has_shape(o) and o not in exclude]
    radius = snap_math.RADIUS * ui_scale
    point_kinds = set(kinds) & set(_POINT_KINDS)
    if point_kinds:
        candidates = _point_candidates(
            visible_bodies, region, rv3d, mouse, point_kinds, radius)
        while candidates:
            found = snap_math.best(candidates, mouse, radius)
            if found is None:
                break
            if through or scene_cache.visible(visible_bodies, region, rv3d, found[1]):
                return found
            candidates = [c for c in candidates if c[2] is not found[1]]
    if "edge" in kinds:
        point = _on_edge(visible_bodies, region, rv3d, mouse, radius, through)
        if point is not None:
            return "edge", point
    if "face" in kinds:
        point = _on_face(visible_bodies, region, rv3d, mouse)
        if point is not None:
            return "face", point
    if "grid" in kinds:
        point = grid_point(context, region, rv3d, mouse, ui_scale)
        if point is not None:
            return "grid", point
    return None
