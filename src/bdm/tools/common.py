# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers shared by several tools."""

from typing import NamedTuple

import bpy
from bpy_extras import view3d_utils
from mathutils import Matrix, Vector

from ..bridge import document, sketch
from ..core import ops, transform
from ..core.errors import InvalidInputError, KernelError
from ..interaction import gizmo_math, picking
from ..interaction.modal import ShapeTool
from ..interaction.state import ui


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


# --- shapes across object frames ------------------------------------------------
def transformed(shape, matrix):
    """``shape`` mapped by a Blender 4x4 matrix."""
    if all(abs(matrix[r][c] - (r == c)) < 1e-9 for r in range(4) for c in range(4)):
        return shape
    return transform.apply_affine(
        shape, tuple(tuple(matrix[r][c] for c in range(3)) for r in range(3)),
        tuple(matrix[r][3] for r in range(3)), "The object transform")


def require_uniform(obj):
    transform.local_length(1.0, tuple(obj.matrix_world.to_scale()))


def world_shape(obj):
    require_uniform(obj)
    return transformed(document.get_shape(obj), obj.matrix_world)


def shape_in(target, other):
    """``other``'s geometry in ``target``'s local frame."""
    require_uniform(target)
    return transformed(document.get_shape(other),
                       target.matrix_world.inverted_safe() @ other.matrix_world)


def is_solid(obj):
    return document.has_shape(obj) and obj.get(document.PROP_KIND) == "solid"


def is_curve(obj):
    return document.has_shape(obj) and obj.get(document.PROP_KIND) == "wire"


def visible_solids(context, around=(), exclude=()):
    """Visible solid bodies whose bounding box meets the world shapes ``around``."""
    from ..core.measure import bounds

    boxes = [bounds(shape) for shape in around]
    found = []
    for obj in context.visible_objects:
        if not is_solid(obj) or obj in exclude:
            continue
        corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        low = [min(c[i] for c in corners) - 1e-3 for i in range(3)]
        high = [max(c[i] for c in corners) + 1e-3 for i in range(3)]
        if any(all(a[i] <= high[i] and b[i] >= low[i] for i in range(3)) for a, b in boxes):
            found.append(obj)
    return found


def combine_in_world(context, tools, mode, exclude=()):
    """Join or cut visible bodies with world-space tool solids; returns changes."""
    from ..core import solids

    bodies = {o.name: o for o in visible_solids(context, tools, exclude)}
    shapes = {name: world_shape(o) for name, o in bodies.items()}
    changes = []
    for key, shape in solids.plan_combine(tools, shapes, mode):
        if key is None:
            changes.append(Change(None, shape, "Solid"))
        else:
            obj = bodies[key]
            changes.append(Change(obj, transformed(shape, obj.matrix_world.inverted_safe())))
    return changes


class Change(NamedTuple):
    target: object  # object to update, or None for a new body
    shape: object
    name: str = ""
    matrix: object = None  # world matrix of a new body
    source: object = None  # body whose materials a new piece takes


def _remove(obj):
    mesh = obj.data
    bpy.data.objects.remove(obj)
    if not mesh.users:
        bpy.data.meshes.remove(mesh)


class ChangeTool(ShapeTool):
    """A tool that updates, adds and consumes bodies in one undo step.

    ``compute`` returns ``[Change, ...]`` and may set ``self.consumed`` to the
    bodies used up by the operation.
    """

    def prepare(self, context):
        super().prepare(context)
        self._temps, self._hidden, self.consumed = [], [], []
        self._before = (context.view_layer.objects.active, list(context.selected_objects))

    def is_idle(self, value):
        return False

    def preview(self, context, value):
        if self.is_idle(value):
            self.restore(context)
            return
        # A previous preview body must not take part in the next computation.
        self._drop_temps(context)
        changes = self.compute(context, value)
        updated = [c.target for c in changes if c.target is not None]
        for obj in self._touched:
            if obj not in updated:
                document.rebuild(obj)
        self._touched = updated
        for change in changes:
            if change.target is None:
                # Draft mesh only, without a B-rep: it can never count as a body.
                temp = bpy.data.objects.new("BDM Preview", bpy.data.meshes.new("BDM Preview"))
                document.preview_mesh(temp, change.shape)
                context.collection.objects.link(temp)
                temp.matrix_world = change.matrix.copy() if change.matrix else Matrix.Identity(4)
                self._temps.append(temp)
            else:
                document.preview_mesh(change.target, change.shape)
        self._show(context, [o for o in self.consumed if o not in updated])

    def _show(self, context, hidden):
        for obj in self._hidden:
            if obj not in hidden:
                obj.hide_set(False)
        for obj in hidden:
            obj.hide_set(True)
        self._hidden = list(hidden)

    def _drop_temps(self, context):
        if not self._temps:
            return
        for obj in self._temps:
            _remove(obj)
        self._temps = []
        self._reselect(context)

    def _reselect(self, context):
        active, selected = self._before
        for obj in selected:
            if not obj.hide_get():
                obj.select_set(True)
        context.view_layer.objects.active = active

    def apply(self, context, value):
        if self.is_idle(value):
            raise InvalidInputError(f"{self.value_name} is zero: nothing to do")
        self.restore(context)  # the preview must not take part
        changes = self.compute(context, value)
        # Everything fallible happens before any Blender data changes.
        prepared = [
            document.prepare(c.shape, c.target.get(document.PROP_QUALITY, "NORMAL")
                             if c.target else document.scene_quality(context))
            for c in changes
        ]
        consumed = list(self.consumed)
        for change, data in zip(changes, prepared):
            if change.target is not None:
                document.commit(change.target, data)
                continue
            new = document.create_object(context, change.shape, change.name or self.bl_label)
            new.matrix_world = change.matrix.copy() if change.matrix else Matrix.Identity(4)
            if change.source is not None:
                for material in change.source.data.materials:
                    new.data.materials.append(material)
        updated = [c.target for c in changes if c.target is not None]
        for obj in consumed:
            if obj not in updated:
                _remove(obj)
        ui.selection.clear()  # ids of the old shapes are meaningless now
        context.view_layer.update()

    def restore(self, context):
        if not hasattr(self, "_temps"):
            return
        super().restore(context)
        self._show(context, [])
        self._drop_temps(context)
        self._reselect(context)


def region(obj):
    return sketch.PROP_REGIONS in obj
