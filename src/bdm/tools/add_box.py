# SPDX-License-Identifier: GPL-3.0-or-later
"""Box (PRM-001). Numeric input and preview come from Blender's redo panel."""

import bpy

from ..bridge import document
from ..core import primitives
from ..core.errors import KernelError
from .registry import Tool


class BDM_OT_add_box(bpy.types.Operator):
    bl_idname = "bdm.add_box"
    bl_label = "Box"
    bl_description = "Add an exact B-rep box at the 3D cursor"
    bl_options = {"REGISTER", "UNDO"}

    # DISTANCE properties follow the scene's unit settings automatically.
    width: bpy.props.FloatProperty(
        name="Width", default=2.0, min=1e-4, subtype="DISTANCE", unit="LENGTH"
    )
    depth: bpy.props.FloatProperty(
        name="Depth", default=2.0, min=1e-4, subtype="DISTANCE", unit="LENGTH"
    )
    height: bpy.props.FloatProperty(
        name="Height", default=2.0, min=1e-4, subtype="DISTANCE", unit="LENGTH"
    )

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        try:
            shape = primitives.make_box(self.width, self.depth, self.height)
            document.create_object(context, shape, "Box")
        except KernelError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


CLASSES = (BDM_OT_add_box,)

TOOL = Tool(
    id="PRM-001",
    label="Box",
    icon="MESH_CUBE",
    group="Primitives",
    operator=BDM_OT_add_box.bl_idname,
    availability=lambda context: context.mode == "OBJECT",
)
