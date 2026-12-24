# SPDX-License-Identifier: GPL-3.0-or-later
"""Box (PRM-001) and the shared interactive behaviour of all primitives."""

import bpy

from ..bridge import document
from ..core import primitives
from ..interaction.modal import ModalTool
from .registry import Tool


def length(name, default, minimum=1e-4):
    # DISTANCE properties follow the scene's unit settings automatically.
    return bpy.props.FloatProperty(
        name=name, default=default, min=minimum, subtype="DISTANCE", unit="LENGTH"
    )


class PrimitiveTool(ModalTool):
    """Drag or type to size the body; all dimensions keep their proportions."""

    dimensions = ()  # property names; the first one is the typed value
    value: bpy.props.FloatProperty(default=0.0, options={"HIDDEN", "SKIP_SAVE"})
    hint = "Drag or type a size  |  Enter / LMB / RMB place  |  Esc cancel"

    def shape(self, sizes):
        raise NotImplementedError

    def _sizes(self, value):
        sizes = [getattr(self, name) for name in self.dimensions]
        factor = value / sizes[0] if value > 0 and sizes[0] > 0 else 1.0
        return [size * factor for size in sizes]

    def prepare(self, context):
        self._preview_object = None
        self._selection = (context.view_layer.objects.active, list(context.selected_objects))

    def default_value(self):
        return getattr(self, self.dimensions[0])

    def value_from_mouse(self, context, mouse):
        moved = (mouse[0] - self._start[0]) * self._world_per_pixel
        return max(self.default_value() + moved, 0.01 * self.default_value())

    def preview(self, context, value):
        shape = self.shape(self._sizes(value))
        if self._preview_object is None:
            self._preview_object = document.create_object(context, shape, self.bl_label)
        else:
            document.preview_mesh(self._preview_object, shape)

    def apply(self, context, value):
        sizes = self._sizes(value)
        shape = self.shape(sizes)
        if self._preview_object is None:
            document.create_object(context, shape, self.bl_label)
        else:
            document.set_shape(self._preview_object, shape)
        self._preview_object = None
        for name, size in zip(self.dimensions, sizes):
            setattr(self, name, size)

    def restore(self, context):
        obj = getattr(self, "_preview_object", None)
        if obj is None:
            return
        mesh = obj.data
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(mesh)
        self._preview_object = None
        active, selected = self._selection
        for other in selected:
            other.select_set(True)
        context.view_layer.objects.active = active


class BDM_OT_add_box(PrimitiveTool, bpy.types.Operator):
    bl_idname = "bdm.add_box"
    bl_label = "Box"
    bl_description = "Add an exact B-rep box at the 3D cursor"
    value_name = "Width"
    dimensions = ("width", "depth", "height")

    width: length("Width", 2.0)
    depth: length("Depth", 2.0)
    height: length("Height", 2.0)

    def shape(self, sizes):
        return primitives.make_box(*sizes)


CLASSES = (BDM_OT_add_box,)

TOOL = Tool(
    id="PRM-001", label="Box", icon="box", group="Solid", operator=BDM_OT_add_box.bl_idname,
    availability=BDM_OT_add_box.poll, description="Exact box at the 3D cursor", add_menu=True,
)
