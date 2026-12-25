# SPDX-License-Identifier: GPL-3.0-or-later
"""Slice (BOL-004), cut with curve or plane (BOL-005), imprint (BOL-006)."""

import bpy
from mathutils import Vector

from ..bridge import document, sketch
from ..core import curves, planes, solids
from ..core.errors import InvalidInputError
from ..interaction import gizmo_math
from .common import (Change, ChangeTool, is_curve, is_solid, object_mode, require_uniform,
                     shape_in, transformed, world_shape)
from .registry import Tool


def _target_and_others(context, what):
    selected = [o for o in context.selected_objects if document.has_shape(o)]
    solid = [o for o in selected if is_solid(o)]
    active = context.view_layer.objects.active
    if active in solid:
        target = active
    elif len(solid) == 1:
        target = solid[0]
    else:
        raise InvalidInputError(f"{what}: select the solid to change and make it active")
    return target, [o for o in selected if o != target]


def _new_pieces(obj, pieces):
    name = obj.name
    return [Change(obj, pieces[0])] + [
        Change(None, piece, name, obj.matrix_world.copy()) for piece in pieces[1:]]


def _curve_normal(context, obj):
    """World normal along which a curve is projected: its sketch plane."""
    if sketch.PROP_PLANE in obj:
        return Vector(planes.loads(obj[sketch.PROP_PLANE]).normal)
    found = curves.find_plane(world_shape(obj))
    return Vector(found[1] if found else sketch.active_plane(context.scene).normal)


def _local_direction(obj, direction):
    return tuple((obj.matrix_world.to_3x3().transposed() @ Vector(direction)).normalized())


def _local_curves(context, target, objects):
    """``[(wires in target frame, local normal)]`` for each curve object."""
    require_uniform(target)
    inverse = target.matrix_world.inverted_safe()
    return [([transformed(world_shape(o), inverse)],
             _local_direction(target, _curve_normal(context, o))) for o in objects]


class BDM_OT_slice(ChangeTool, bpy.types.Operator):
    bl_idname = "bdm.slice"
    bl_label = "Slice"
    bl_description = "Divide the active solid into separate bodies where other bodies cross it"
    value_kind = None
    hint = "K keep cutting bodies  |  Enter / LMB / RMB confirm  |  Esc cancel"

    keep_tools: bpy.props.BoolProperty(name="Keep Cutting Bodies", default=False)
    value: bpy.props.FloatProperty(options={"HIDDEN"})

    def prepare(self, context):
        super().prepare(context)
        self.target, self.others = _target_and_others(context, "Slice")
        if not self.others or any(is_curve(o) for o in self.others):
            raise InvalidInputError(
                "Slice needs a second solid or surface (use Cut for curves)")

    def compute(self, context, value):
        cutters = [shape_in(self.target, o) for o in self.others]
        pieces = solids.slice_solid(document.get_shape(self.target), cutters)
        self.consumed = [] if self.keep_tools else list(self.others)
        return _new_pieces(self.target, pieces)

    def hud_options(self):
        return (("KEEP", "Keep cutters", self.keep_tools),)

    def hud_option(self, context, option_id):
        self.keep_tools = not self.keep_tools

    def key(self, context, event):
        if event.type != "K":
            return False
        self.hud_option(context, "KEEP")
        return True


class BDM_OT_cut(ChangeTool, bpy.types.Operator):
    bl_idname = "bdm.cut"
    bl_label = "Cut"
    bl_description = ("Cut solids with the selected curves, or with the active construction "
                      "plane when no curve is selected")
    value_name = "Offset"
    follow_mouse = False
    hint = ("B keep both / above / below  |  Type or drag the arrow to offset the plane  |  "
            "Enter / LMB / RMB confirm  |  Esc cancel")

    value: bpy.props.FloatProperty(
        name="Plane Offset", subtype="DISTANCE", unit="LENGTH", options={"SKIP_SAVE"})
    keep: bpy.props.EnumProperty(
        name="Keep", items=[(k, k.title(), "") for k in solids.KEEP], default="BOTH",
        options={"SKIP_SAVE"})

    def prepare(self, context):
        super().prepare(context)
        selected = list(context.selected_objects)
        self.targets = [o for o in selected if is_solid(o)]
        self.cutters = [o for o in selected if is_curve(o)]
        if not self.targets:
            raise InvalidInputError("Cut: select the solid (and curves to cut it with)")
        self.plane = sketch.active_plane(context.scene)
        self._pivot = Vector(self.plane.origin)
        if self.cutters:
            self.value_kind = None

    def compute(self, context, value):
        changes = []
        for target in self.targets:
            shape = document.get_shape(target)
            if self.cutters:
                pieces = [shape]
                for wires, normal in _local_curves(context, target, self.cutters):
                    pieces = solids.cut_curves(shape, wires, normal) if len(pieces) == 1 \
                        else pieces
                    shape = pieces[0]
            else:
                require_uniform(target)
                normal = Vector(self.plane.normal)
                origin = Vector(self.plane.origin) + normal * value
                pieces = solids.cut_plane(
                    shape, tuple(target.matrix_world.inverted_safe() @ origin),
                    _local_direction(target, normal), self.keep)
            changes += _new_pieces(target, pieces)
        return changes

    def gizmo(self, context):
        if self.cutters:
            return []
        normal = Vector(self.plane.normal)
        return gizmo_math.arrow_handle(
            tuple(Vector(self.plane.origin) + normal * self._current), tuple(normal),
            self.gizmo_size(context))

    def value_from_mouse(self, context, mouse):
        return self.value + (mouse[1] - self._start[1]) * self._world_per_pixel

    def extra_fields(self):
        if getattr(self, "cutters", None):
            return [("With", ", ".join(o.name for o in self.cutters))]
        return [("Plane", self.plane.name)]

    def hud_options(self):
        if self.cutters:
            return ()
        return tuple((k, f"Keep {k.lower()}", self.keep == k) for k in solids.KEEP)

    def hud_option(self, context, option_id):
        self.keep = option_id

    def key(self, context, event):
        if event.type != "B" or self.cutters:
            return False
        self.keep = solids.KEEP[(solids.KEEP.index(self.keep) + 1) % len(solids.KEEP)]
        return True


class BDM_OT_imprint(ChangeTool, bpy.types.Operator):
    bl_idname = "bdm.imprint"
    bl_label = "Imprint"
    bl_description = ("Draw the selected curves, or the outline of other bodies, onto the faces "
                      "of the active solid")
    value_kind = None
    hint = "Enter / LMB / RMB confirm  |  Esc cancel"

    value: bpy.props.FloatProperty(options={"HIDDEN"})

    def prepare(self, context):
        super().prepare(context)
        self.target, self.others = _target_and_others(context, "Imprint")
        if not self.others:
            raise InvalidInputError("Imprint: also select the curves or a body to imprint")

    def compute(self, context, value):
        shape = document.get_shape(self.target)
        drawn = [o for o in self.others if is_curve(o)]
        for wires, normal in _local_curves(context, self.target, drawn):
            shape = solids.imprint(shape, wires, normal)
        for other in self.others:
            if other not in drawn:
                shape = solids.imprint(shape, other=shape_in(self.target, other))
        return [Change(self.target, shape)]


CLASSES = (BDM_OT_slice, BDM_OT_cut, BDM_OT_imprint)
TOOLS = (
    Tool("BOL-004", "Slice", "slice", "Solid", "bdm.slice",
         hotkey={"type": "K", "shift": True}, availability=object_mode,
         description="Split a solid with another body"),
    Tool("BOL-005", "Cut", "cut", "Solid", "bdm.cut", hotkey={"type": "K"},
         availability=object_mode, description="Cut solids with curves or the plane"),
    Tool("BOL-006", "Imprint", "imprint", "Solid", "bdm.imprint", hotkey={"type": "I"},
         availability=object_mode, description="Add curve or body edges to faces"),
)
