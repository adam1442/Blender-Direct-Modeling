# SPDX-License-Identifier: GPL-3.0-or-later
"""Cylinder, sphere, cone, torus (PRM-002..005). Temporary redo-panel versions."""

import bpy

from ..bridge import document
from ..core import primitives
from ..core.errors import KernelError
from .registry import Tool


def _length(name, default, minimum=1e-4):
    # DISTANCE properties follow the scene's unit settings automatically.
    return bpy.props.FloatProperty(
        name=name, default=default, min=minimum, subtype="DISTANCE", unit="LENGTH"
    )


class _AddPrimitive:
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        try:
            document.create_object(context, self.build(), self.bl_label)
        except KernelError as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class BDM_OT_add_cylinder(_AddPrimitive, bpy.types.Operator):
    bl_idname = "bdm.add_cylinder"
    bl_label = "Cylinder"
    bl_description = "Add an exact B-rep cylinder at the 3D cursor"

    radius: _length("Radius", 1.0)
    height: _length("Height", 2.0)

    def build(self):
        return primitives.make_cylinder(self.radius, self.height)


class BDM_OT_add_sphere(_AddPrimitive, bpy.types.Operator):
    bl_idname = "bdm.add_sphere"
    bl_label = "Sphere"
    bl_description = "Add an exact B-rep sphere at the 3D cursor"

    radius: _length("Radius", 1.0)

    def build(self):
        return primitives.make_sphere(self.radius)


class BDM_OT_add_cone(_AddPrimitive, bpy.types.Operator):
    bl_idname = "bdm.add_cone"
    bl_label = "Cone"
    bl_description = "Add an exact B-rep cone or frustum at the 3D cursor"

    radius1: _length("Bottom Radius", 1.0, 0.0)
    radius2: _length("Top Radius", 0.0, 0.0)
    height: _length("Height", 2.0)

    def build(self):
        return primitives.make_cone(self.radius1, self.radius2, self.height)


class BDM_OT_add_torus(_AddPrimitive, bpy.types.Operator):
    bl_idname = "bdm.add_torus"
    bl_label = "Torus"
    bl_description = "Add an exact B-rep torus at the 3D cursor"

    major_radius: _length("Ring Radius", 1.5)
    minor_radius: _length("Tube Radius", 0.4)

    def build(self):
        return primitives.make_torus(self.major_radius, self.minor_radius)


CLASSES = (BDM_OT_add_cylinder, BDM_OT_add_sphere, BDM_OT_add_cone, BDM_OT_add_torus)

TOOLS = tuple(
    Tool(
        id=tool_id,
        label=cls.bl_label,
        icon=icon,
        group="Primitives",
        operator=cls.bl_idname,
        availability=lambda context: context.mode == "OBJECT",
    )
    for tool_id, cls, icon in (
        ("PRM-002", BDM_OT_add_cylinder, "MESH_CYLINDER"),
        ("PRM-003", BDM_OT_add_sphere, "MESH_UVSPHERE"),
        ("PRM-004", BDM_OT_add_cone, "MESH_CONE"),
        ("PRM-005", BDM_OT_add_torus, "MESH_TORUS"),
    )
)
