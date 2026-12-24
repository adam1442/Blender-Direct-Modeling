# SPDX-License-Identifier: GPL-3.0-or-later
"""Construction planes: world, from a face, through 3 points, view, grid (PLN-001)."""

import bpy
from mathutils import Matrix, Vector

from ..bridge import sketch as bridge
from ..core import ops, planes
from ..core.document import WORLD_PLANES
from ..core.errors import InvalidInputError, KernelError
from ..interaction import modal, picking
from ..interaction.state import SketchOverlay, ui
from .common import object_mode
from .registry import Tool
from .sketch_tools import on_plane

_WORLD = dict(zip(("XY", "XZ", "YZ"), WORLD_PLANES))


def plane_of_face(context):
    targets = picking.selected_refs(context, "face")
    if not targets:
        raise InvalidInputError("Press 3 and click a flat face first")
    obj, ids = targets[0]
    shape = bridge.world_shape(obj)
    center, normal = ops.face_frame(shape, ids[0])
    plane = planes.from_normal(center, normal, "Face")
    if not ops.is_planar(shape, ids[0]):
        raise InvalidInputError("The face is not flat")
    return plane


def align_view(context, plane):
    """Look straight down the plane normal, orthographically."""
    data = getattr(context, "region_data", None)
    if data is None:
        area = getattr(context, "area", None)
        if area is None or area.type != "VIEW_3D":
            return False
        data = area.spaces.active.region_3d
    rotation = Matrix((plane.x_axis, plane.y_axis, plane.normal)).transposed()
    data.view_rotation = rotation.to_quaternion()
    data.view_perspective = "ORTHO"
    local = planes.to_local(plane, tuple(data.view_location))
    data.view_location = Vector(planes.to_world(plane, *local))
    return True


class BDM_OT_plane(bpy.types.Operator):
    bl_idname = "bdm.plane"
    bl_label = "Construction Plane"
    bl_description = "Choose where new curves are drawn"
    bl_options = {"REGISTER", "UNDO"}

    action: bpy.props.EnumProperty(name="Action", items=[
        ("XY", "World XY", ""), ("XZ", "World XZ", ""), ("YZ", "World YZ", ""),
        ("FACE", "From Face", ""), ("VIEW", "Look At Plane", ""), ("GRID", "Show Grid", "")])

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        scene = context.scene
        if self.action == "GRID":
            scene[bridge.SCENE_GRID] = not bridge.grid_visible(scene)
        elif self.action == "VIEW":
            if not align_view(context, bridge.active_plane(scene)):
                self.report({"WARNING"}, "No 3D View to align")
                return {"CANCELLED"}
        else:
            try:
                plane = _WORLD.get(self.action) or plane_of_face(context)
            except KernelError as exc:
                self.report({"WARNING"}, str(exc))
                ui.say(str(exc), True)
                return {"CANCELLED"}
            bridge.set_active_plane(scene, plane)
            ui.say(f"Drawing on the {plane.name} plane")
        if context.area:
            context.area.tag_redraw()
        return {"FINISHED"}


class BDM_OT_plane_3point(modal.ModalTool, bpy.types.Operator):
    bl_idname = "bdm.plane_3point"
    bl_label = "3-Point Plane"
    bl_description = "Construction plane through three points"

    value_kind = None
    follow_mouse = False
    uses_snap = True
    hint = "Click origin, X direction, then a third point  |  Esc cancel"

    points: bpy.props.StringProperty(name="Points", description="x,y,z;x,y,z;x,y,z",
                                     options={"SKIP_SAVE"})

    def prepare(self, context):
        self._points = []

    def default_value(self):
        return 0.0

    def apply(self, context, value):
        points = self._points
        if not points and self.points:
            try:
                points = [tuple(map(float, p.split(","))) for p in self.points.split(";")]
            except ValueError:
                points = []
        if len(points) != 3 or any(len(p) != 3 for p in points):
            raise InvalidInputError("A plane needs three points")
        bridge.set_active_plane(context.scene, planes.from_points(*points))

    def extra_fields(self):
        return [("Points", f"{len(getattr(self, '_points', []))} of 3")]

    def restore(self, context):
        ui.sketch = None

    def _point(self, context):
        found = self.snap(context)
        if found:
            return Vector(found[1])
        return on_plane(context, self._raw, bridge.active_plane(context.scene))

    def _handle(self, context, event):
        if event.type == "MOUSEMOVE":
            self._raw = (event.mouse_region_x, event.mouse_region_y)
            point = self._point(context)
            shown = self._points + ([tuple(point)] if point is not None else [])
            ui.sketch = SketchOverlay(points=shown, guides=[shown])
            context.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.type == "LEFTMOUSE" and event.value == "PRESS" and not event.alt \
                and self._widget(event) is None:
            self._raw = (event.mouse_region_x, event.mouse_region_y)
            point = self._point(context)
            if point is not None:
                self._points.append(tuple(point))
            if len(self._points) == 3:
                return self._confirm(context)
            self._update_hud(context)
            return {"RUNNING_MODAL"}
        if event.type in modal.NAVIGATION:
            return {"PASS_THROUGH"}
        if event.value == "PRESS" and event.type in ("ESC", "RIGHTMOUSE"):
            return self._abort(context)
        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            return super()._handle(context, event)
        return {"RUNNING_MODAL"}


def _tool(tool_id, label, icon, action, description, hotkey=None):
    return Tool(tool_id, label, icon, "Plane", "bdm.plane", hotkey=hotkey,
                availability=object_mode, props={"action": action}, description=description)


CLASSES = (BDM_OT_plane, BDM_OT_plane_3point)
TOOLS = (
    _tool("PLN-001", "World XY", "plane_xy", "XY", "Draw on the ground plane"),
    _tool("PLN-002", "World XZ", "plane_xz", "XZ", "Draw on the front plane"),
    _tool("PLN-003", "World YZ", "plane_yz", "YZ", "Draw on the side plane"),
    _tool("PLN-004", "From Face", "plane_face", "FACE", "Draw on the selected flat face"),
    Tool("PLN-005", "3 Points", "plane_3point", "Plane", "bdm.plane_3point",
         availability=object_mode, description="Plane through three points"),
    _tool("PLN-006", "Look At", "plane_view", "VIEW", "Align the view to the plane",
          {"type": "V", "shift": True}),
    _tool("PLN-007", "Grid", "plane_grid", "GRID", "Show or hide the plane grid",
          {"type": "G", "shift": True}),
)
