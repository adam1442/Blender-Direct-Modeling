# SPDX-License-Identifier: GPL-3.0-or-later
"""Delete bodies, or delete faces and heal the gap (MOD-008)."""

import bpy

from ..bridge import document, sketch
from ..core import ops
from ..core.errors import KernelError
from ..interaction import picking
from ..interaction.state import ui
from .common import object_mode
from .registry import Tool


class BDM_OT_delete(bpy.types.Operator):
    bl_idname = "bdm.delete"
    bl_label = "Delete"
    bl_description = "Delete selected bodies, or selected faces (healing the gap)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def _fail(self, message):
        self.report({"WARNING"}, message)
        ui.say(message, True)
        return {"CANCELLED"}

    def execute(self, context):
        mode = ui.selection.mode
        if mode == "FACE":
            targets = picking.selected_refs(context, "face")
            if not targets:
                return self._fail("Click a face to delete (4 then X deletes bodies)")
            try:
                prepared = [
                    (obj, document.prepare(
                        ops.delete_faces(document.get_shape(obj), ids),
                        obj.get(document.PROP_QUALITY, "NORMAL")))
                    for obj, ids in targets
                ]
            except KernelError as exc:
                return self._fail(str(exc))
            for obj, result in prepared:
                document.commit(obj, result)
        elif mode in ("EDGE", "VERTEX"):
            # Never fall through to deleting whole bodies from a sub-element mode.
            return self._fail("Edges and vertices cannot be deleted: use faces (3) or bodies (4)")
        else:
            objects = list(context.selected_objects)
            if not objects:
                return self._fail("Nothing is selected")
            for obj in objects:
                bpy.data.objects.remove(obj)
        ui.selection.clear()
        sketch.after_edit(context)
        return {"FINISHED"}


CLASSES = (BDM_OT_delete,)
TOOL = Tool("MOD-008", "Delete", "delete", "Modify", "bdm.delete", hotkey={"type": "X"},
            alt_hotkey={"type": "DEL"}, availability=object_mode,
            description="Delete bodies, or faces with healing")
