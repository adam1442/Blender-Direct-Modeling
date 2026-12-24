# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild the display mesh (FND-005) and apply object scale (FND-006)."""

import bpy

from ..bridge import document
from ..core import transform
from ..core.errors import KernelError
from .registry import Tool


def _available(context):
    return context.mode == "OBJECT" and document.has_shape(context.active_object)


def _targets(context):
    objects = [o for o in context.selected_objects if document.has_shape(o)]
    active = context.active_object
    if document.has_shape(active) and active not in objects:
        objects.append(active)
    return objects


class _BodyOperator:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return _available(context)


class BDM_OT_rebuild(_BodyOperator, bpy.types.Operator):
    bl_idname = "bdm.rebuild"
    bl_label = "Rebuild Mesh"
    bl_description = "Re-create the display mesh from the exact geometry"

    def execute(self, context):
        quality = document.scene_quality(context)
        failed = []
        for obj in _targets(context):
            try:
                document.rebuild(obj, quality)
            except KernelError as exc:
                failed.append(f"{obj.name}: {exc}")
        if failed:
            # FINISHED keeps one undo step for the objects that did change.
            self.report({"ERROR"}, "; ".join(failed))
        return {"FINISHED"}


class BDM_OT_apply_scale(_BodyOperator, bpy.types.Operator):
    bl_idname = "bdm.apply_scale"
    bl_label = "Apply Scale"
    bl_description = "Bake the object scale into the exact geometry"

    def execute(self, context):
        try:
            # Compute every result before changing any object.
            results = [
                (obj, document.prepare(
                    transform.bake_scale(document.get_shape(obj), tuple(obj.scale)),
                    obj.get(document.PROP_QUALITY, "NORMAL"),
                ))
                for obj in _targets(context)
            ]
        except KernelError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        for obj, prepared in results:
            document.commit(obj, prepared)
            obj.scale = (1.0, 1.0, 1.0)
        return {"FINISHED"}


CLASSES = (BDM_OT_rebuild, BDM_OT_apply_scale)

TOOLS = (
    Tool("FND-005", "Rebuild Mesh", "rebuild", "Modify", BDM_OT_rebuild.bl_idname,
         availability=_available, requires="Select a body first", description="Re-create the display mesh"),
    Tool("FND-006", "Apply Scale", "apply_scale", "Modify", BDM_OT_apply_scale.bl_idname,
         availability=_available, requires="Select a body first", description="Bake object scale into the geometry"),
)
