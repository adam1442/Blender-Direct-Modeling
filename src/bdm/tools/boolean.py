# SPDX-License-Identifier: GPL-3.0-or-later
"""Union, difference, intersect (BOL-001..003). The active body is the target."""

import bpy

from ..bridge import document
from ..core import booleans, ops, transform
from ..core.errors import InvalidInputError
from ..interaction.modal import ShapeTool
from ..interaction.state import ui
from .common import object_mode, selected_bodies
from .registry import Tool


def _available(context):
    return object_mode(context) and len(selected_bodies(context)) >= 2


def _in_frame(target, other):
    """``other``'s exact geometry expressed in ``target``'s local frame."""
    matrix = target.matrix_world.inverted_safe() @ other.matrix_world
    return transform.apply_affine(
        document.get_shape(other),
        tuple(tuple(matrix[r][c] for c in range(3)) for r in range(3)),
        tuple(matrix[r][3] for r in range(3)),
        "Boolean",
    )


class BDM_OT_boolean(ShapeTool, bpy.types.Operator):
    bl_idname = "bdm.boolean"
    bl_label = "Boolean"
    bl_description = "Combine selected bodies into the active one"
    value_kind = None
    hint = "U union  D difference  I intersect  K keep tools  F fuzzy retry  |  Enter / LMB / RMB confirm  |  Esc cancel"

    operation: bpy.props.EnumProperty(
        name="Operation", items=[(o, o.title(), "") for o in ops.BOOLEANS], default="DIFFERENCE"
    )
    keep_tools: bpy.props.BoolProperty(name="Keep Tool Bodies", default=False)
    fuzzy: bpy.props.FloatProperty(
        name="Fuzzy Value", default=0.0, min=0.0, max=booleans.MAX_FUZZY, precision=5,
        subtype="DISTANCE", unit="LENGTH", options={"SKIP_SAVE"},
        description="Treat geometry closer than this as touching")
    value: bpy.props.FloatProperty(options={"HIDDEN"})

    def prepare(self, context):
        super().prepare(context)
        bodies = selected_bodies(context)
        target = context.view_layer.objects.active
        if target not in bodies or len(bodies) < 2:
            raise InvalidInputError(
                "Press 4, click the body to keep last, Shift+click to add the others"
            )
        self._suggested = None
        self.target = target
        self.others = [o for o in bodies if o != target]

    def _hide(self, hidden):
        for obj in self.others:
            obj.hide_set(hidden)
            if not hidden:
                obj.select_set(True)

    def is_idle(self, value):
        return False

    def compute(self, context, value):
        shapes = [_in_frame(self.target, o) for o in self.others]
        try:
            result = ops.boolean(self.operation, document.get_shape(self.target), shapes,
                                 self.local(self.target, self.fuzzy))
        except booleans.BooleanError as exc:
            self._suggested = exc.fuzzy
            raise
        self._suggested = None
        return [(self.target, result)]

    def preview(self, context, value):
        super().preview(context, value)
        self._hide(True)

    def apply(self, context, value):
        super().apply(context, value)
        if self.keep_tools:
            self._hide(False)
        else:
            for obj in self.others:
                mesh = obj.data
                bpy.data.objects.remove(obj)
                if not mesh.users:
                    bpy.data.meshes.remove(mesh)
        ui.selection.clear()

    def restore(self, context):
        had_preview = bool(getattr(self, "_touched", None))
        super().restore(context)
        if had_preview:
            self._hide(False)

    def hud_options(self):
        items = [(o, o.title(), self.operation == o) for o in ops.BOOLEANS]
        fuzzy = f"Fuzzy {self.fuzzy:g}" if self.fuzzy else "Fuzzy off"
        return (*items, ("KEEP", "Keep tools", self.keep_tools),
                ("FUZZY", fuzzy, self.fuzzy > 0))

    def hud_option(self, context, option_id):
        if option_id == "KEEP":
            self.keep_tools = not self.keep_tools
        elif option_id == "FUZZY":
            # Take the value the failure message offered, else step through.
            steps = booleans.FUZZY_STEPS
            larger = [s for s in steps if s > self.fuzzy + 1e-9]
            self.fuzzy = self._suggested or (larger[0] if larger else 0.0)
            self._suggested = None
        else:
            self.operation = option_id

    def key(self, context, event):
        choices = {"U": "UNION", "D": "DIFFERENCE", "I": "INTERSECT", "K": "KEEP",
                   "F": "FUZZY"}
        if event.type == "Q":
            names = list(ops.BOOLEANS)
            self.operation = names[(names.index(self.operation) + 1) % len(names)]
        elif event.type in choices:
            self.hud_option(context, choices[event.type])
        else:
            return False
        return True


CLASSES = (BDM_OT_boolean,)
TOOL = Tool("BOL-001", "Boolean", "boolean", "Solid", "bdm.boolean", hotkey={"type": "Q"},
            availability=_available,
            requires="Select two bodies first: press 4, click one, Shift+click the other",
            description="Union, difference or intersect two bodies")
