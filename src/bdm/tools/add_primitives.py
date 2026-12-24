# SPDX-License-Identifier: GPL-3.0-or-later
"""Cylinder, sphere, cone, torus (PRM-002..005)."""

import bpy

from ..core import primitives
from .add_box import PrimitiveTool, length
from .registry import Tool


class BDM_OT_add_cylinder(PrimitiveTool, bpy.types.Operator):
    bl_idname = "bdm.add_cylinder"
    bl_label = "Cylinder"
    bl_description = "Add an exact B-rep cylinder at the 3D cursor"
    value_name = "Radius"
    dimensions = ("radius", "height")

    radius: length("Radius", 1.0)
    height: length("Height", 2.0)

    def shape(self, sizes):
        return primitives.make_cylinder(*sizes)


class BDM_OT_add_sphere(PrimitiveTool, bpy.types.Operator):
    bl_idname = "bdm.add_sphere"
    bl_label = "Sphere"
    bl_description = "Add an exact B-rep sphere at the 3D cursor"
    value_name = "Radius"
    dimensions = ("radius",)

    radius: length("Radius", 1.0)

    def shape(self, sizes):
        return primitives.make_sphere(*sizes)


class BDM_OT_add_cone(PrimitiveTool, bpy.types.Operator):
    bl_idname = "bdm.add_cone"
    bl_label = "Cone"
    bl_description = "Add an exact B-rep cone or frustum at the 3D cursor"
    value_name = "Bottom Radius"
    dimensions = ("radius1", "height", "radius2")

    radius1: length("Bottom Radius", 1.0, 0.0)
    radius2: length("Top Radius", 0.0, 0.0)
    height: length("Height", 2.0)

    def shape(self, sizes):
        return primitives.make_cone(sizes[0], sizes[2], sizes[1])


class BDM_OT_add_torus(PrimitiveTool, bpy.types.Operator):
    bl_idname = "bdm.add_torus"
    bl_label = "Torus"
    bl_description = "Add an exact B-rep torus at the 3D cursor"
    value_name = "Ring Radius"
    dimensions = ("major_radius", "minor_radius")

    major_radius: length("Ring Radius", 1.5)
    minor_radius: length("Tube Radius", 0.4)

    def shape(self, sizes):
        return primitives.make_torus(*sizes)


CLASSES = (BDM_OT_add_cylinder, BDM_OT_add_sphere, BDM_OT_add_cone, BDM_OT_add_torus)

TOOLS = tuple(
    Tool(
        id=tool_id, label=cls.bl_label, icon=cls.bl_label.lower(), group="Solid",
        operator=cls.bl_idname, availability=cls.poll,
        description=f"Exact {cls.bl_label.lower()} at the 3D cursor", add_menu=True,
    )
    for tool_id, cls in zip(("PRM-002", "PRM-003", "PRM-004", "PRM-005"), CLASSES)
)
