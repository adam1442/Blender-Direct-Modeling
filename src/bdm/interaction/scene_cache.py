# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-body geometry for picking and snapping: arrays, BVH, projection, ray casts.

Everything is in object-local coordinates, so moving a body costs nothing. An
entry is rebuilt only when the B-rep hash of its mesh changes.
"""

import numpy as np
from bpy_extras import view3d_utils
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..bridge import document
from ..core.cache import LruCache

_cache = LruCache(64)
ORTHO_BACKOFF = 1000.0  # far enough to start outside, near enough for float precision


class Geometry:
    def __init__(self, mesh):
        count = len(mesh.vertices)
        self.co = np.zeros(count * 3, np.float32)
        mesh.vertices.foreach_get("co", self.co)
        self.co = self.co.reshape(count, 3).astype(np.float64)
        self.edges = np.zeros(len(mesh.edges) * 2, np.int32)
        mesh.edges.foreach_get("vertices", self.edges)
        self.edges = self.edges.reshape(-1, 2)
        self.edge_ids = self._ids(mesh, document.ATTR_EDGE, len(mesh.edges))
        self.vertex_ids = self._ids(mesh, document.ATTR_VERTEX, count)
        mesh.calc_loop_triangles()
        total = len(mesh.loop_triangles)
        self.tris = np.zeros(total * 3, np.int32)
        mesh.loop_triangles.foreach_get("vertices", self.tris)
        self.tris = self.tris.reshape(-1, 3)
        polygon = np.zeros(total, np.int32)
        mesh.loop_triangles.foreach_get("polygon_index", polygon)
        faces = self._ids(mesh, document.ATTR_FACE, len(mesh.polygons))
        self.tri_face = faces[polygon] if total else polygon
        self._bvh = None

    @staticmethod
    def _ids(mesh, name, count):
        values = np.full(count, -1, np.int32)
        attribute = mesh.attributes.get(name)
        if attribute is not None and len(attribute.data) == count:
            attribute.data.foreach_get("value", values)
        return values

    @property
    def bvh(self):
        if self._bvh is None and len(self.tris):
            self._bvh = BVHTree.FromPolygons(
                self.co.tolist(), self.tris.tolist(), all_triangles=True)
        return self._bvh


def geometry(obj):
    mesh = obj.data
    stamp = mesh.get(document.MESH_HASH, "")
    if stamp in ("", "preview"):
        return Geometry(mesh)
    # Body meshes are tessellated from the stored text: equal key, equal data.
    key = (stamp, len(mesh.vertices), len(mesh.polygons), mesh.session_uid)
    return _cache.get(key, lambda: Geometry(mesh))


def clear():
    _cache.clear()


def project(region, rv3d, points, matrix=None):
    """``(screen (N, 2), valid (N,))`` of local points under ``matrix``."""
    view = np.array(rv3d.perspective_matrix, dtype=np.float64)
    if matrix is not None:
        view = view @ np.array(matrix, dtype=np.float64)
    if not len(points):
        return np.zeros((0, 2)), np.zeros(0, bool)
    clip = points @ view[:, :3].T + view[:, 3]
    valid = clip[:, 3] > 1e-6
    w = np.where(valid, clip[:, 3], 1.0)
    screen = (clip[:, :2] / w[:, None] + 1.0) * (region.width / 2.0, region.height / 2.0)
    return screen, valid


def world(points, matrix):
    m = np.array(matrix, dtype=np.float64)
    return points @ m[:3, :3].T + m[:3, 3]


def ray(region, rv3d, coord):
    origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, coord)
    direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
    if not rv3d.is_perspective:  # the origin may lie inside the scene
        origin = origin - direction * ORTHO_BACKOFF
    return origin, direction


def cast(objects, origin, direction):
    """Nearest BDM surface on a world ray: (obj, triangle, location, distance)."""
    best = None
    for obj in objects:
        tree = geometry(obj).bvh
        if tree is None:
            continue
        matrix = obj.matrix_world
        inverse = matrix.inverted_safe()
        local = inverse.to_3x3() @ direction
        if local.length < 1e-12:
            continue
        location, _, index, _ = tree.ray_cast(inverse @ origin, local.normalized())
        if location is None:
            continue
        point = matrix @ location
        distance = (point - origin).length
        # A sketch region lies exactly on the face it was drawn on: it must win
        # the tie, or it could never be clicked.
        if best is None:
            wins = True
        else:
            tie = abs(distance - best[3]) <= 1e-5 * max(1.0, distance)
            region, held = "bdm_regions" in obj, "bdm_regions" in best[0]
            wins = region if tie and region != held else distance < best[3]
        if wins:
            best = (obj, index, point, distance)
    return best


def visible(objects, region, rv3d, point):
    """Is ``point`` (world) not hidden behind a surface?"""
    point = Vector(point)
    coord = view3d_utils.location_3d_to_region_2d(region, rv3d, point)
    if coord is None:
        return False
    origin, direction = ray(region, rv3d, coord)
    hit = cast(objects, origin, direction)
    if hit is None:
        return True
    distance = (point - origin).length
    # Allow for tessellation: points on a curved face sit slightly off the facets.
    # Scaled by the body, not the ray: orthographic rays start far away.
    slack = max(max(hit[0].dimensions) * 3e-3, 1e-4)
    return distance <= hit[3] + slack
