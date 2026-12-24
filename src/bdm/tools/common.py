# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers shared by several tools."""

from bpy_extras import view3d_utils
from mathutils import Vector

from ..bridge import document
from ..core import ops
from ..core.errors import InvalidInputError, KernelError
from ..interaction import gizmo_math, picking
from ..interaction.modal import ShapeTool


def object_mode(context):
    return context.mode == "OBJECT"


def selected_bodies(context):
    return [o for o in context.selected_objects if document.has_shape(o)]


class FaceDistanceTool(ShapeTool):
    """A distance measured along the normal of the first selected face."""

    _normal = None

    def gizmo(self, context):
        """An arrow on the face, pointing the way the distance grows."""
        if self._normal is None or self._pivot is None:
            return []
        value = self._current
        origin = self._pivot + self._normal * value
        return gizmo_math.arrow_handle(tuple(origin), tuple(self._normal), self.gizmo_size(context))

    def set_pivot(self, obj, face_id):
        try:
            center, normal = ops.face_frame(document.get_shape(obj), face_id)
        except KernelError:
            return
        matrix = obj.matrix_world
        self._pivot = matrix @ Vector(center)
        self._normal = (matrix.to_3x3().inverted_safe().transposed() @ Vector(normal)).normalized()

    def value_from_mouse(self, context, mouse):
        region, data = context.region, context.region_data
        delta = Vector((mouse[0] - self._start[0], mouse[1] - self._start[1]))
        if self._normal is not None and data is not None:
            base = view3d_utils.location_3d_to_region_2d(region, data, self._pivot)
            tip = view3d_utils.location_3d_to_region_2d(region, data, self._pivot + self._normal)
            if base is not None and tip is not None:
                axis = tip - base
                # Looking straight down the normal: fall back to vertical motion.
                if axis.length * self._world_per_pixel > 0.2:
                    return delta.dot(axis) / axis.length_squared
        return delta.y * self._world_per_pixel


def require_faces(context, verb):
    targets = picking.selected_refs(context, "face")
    if not targets:
        raise InvalidInputError(f"Press 3 and click a face to {verb}")
    return targets
