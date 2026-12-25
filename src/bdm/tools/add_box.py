# SPDX-License-Identifier: GPL-3.0-or-later
"""Box (PRM-001) and the shared interactive placement of all primitives."""

import bpy
from mathutils import Matrix, Vector

from ..bridge import document, sketch
from ..core import ops, planes
from ..core import primitives
from ..core.errors import InvalidInputError, KernelError
from ..interaction import modal, scene_cache
from ..interaction.modal import ModalTool
from ..interaction.place_state import LABELS, Placement
from ..interaction.state import ui
from .registry import Tool


def length(name, default, minimum=1e-4):
    # DISTANCE properties follow the scene's unit settings automatically.
    return bpy.props.FloatProperty(
        name=name, default=default, min=minimum, subtype="DISTANCE", unit="LENGTH"
    )


class PrimitiveTool(ModalTool):
    """Click the base point, then each size; everything snaps and can be typed.

    ``execute`` (scripts, redo) places the body at the 3D cursor, or at
    ``origin``/``rotation`` once it has been placed interactively.
    """

    kind = ""  # key of place_state.STAGES
    dimensions = ()  # property names
    value_kind = None
    follow_mouse = False
    value: bpy.props.FloatProperty(default=0.0, options={"HIDDEN", "SKIP_SAVE"})
    placed: bpy.props.BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})
    origin: bpy.props.FloatVectorProperty(
        name="Centre", subtype="TRANSLATION", options={"SKIP_SAVE"})
    rotation: bpy.props.FloatVectorProperty(
        name="Rotation", subtype="EULER", options={"SKIP_SAVE"})
    hint = ("Click to place, then click or type each size  |  Tab next value  Backspace back  |  "
            "Enter / RMB finish  |  Esc cancel")

    def shape(self, sizes):
        raise NotImplementedError

    def _sizes(self):
        return [getattr(self, name) for name in self.dimensions]

    def invoke(self, context, event):
        # Started from the sidebar there is nothing to click: place at the cursor.
        if context.region is None or context.region.type != "WINDOW":
            return self.execute(context)
        return super().invoke(context, event)

    def prepare(self, context):
        self._preview_object = None
        self._selection = (context.view_layer.objects.active, list(context.selected_objects))
        self._placement = Placement(self.kind, {n: getattr(self, n) for n in self.dimensions})
        plane = sketch.active_plane(context.scene)
        self._frame = (Vector(plane.x_axis), Vector(plane.y_axis), Vector(plane.normal))
        self._base = None  # first clicked point (world)
        self._cursor = None

    def default_value(self):
        return 0.0

    # --- geometry -----------------------------------------------------------
    def _place_object(self, obj):
        if self.placed:
            obj.location = self.origin
            obj.rotation_euler = self.rotation

    def _show(self, context):
        shape = self.shape(self._sizes())
        if self._preview_object is None:
            self._preview_object = document.create_object(context, shape, self.bl_label)
        else:
            document.preview_mesh(self._preview_object, shape)
        self._place_object(self._preview_object)

    def _sync(self):
        """Copy the placement into the operator properties."""
        state = self._placement
        for name in self.dimensions:
            if name in state.sizes:
                setattr(self, name, state.sizes[name])
        x, y, n = self._frame
        anchor = self._base if self._base is not None else self._cursor
        if anchor is None:
            return
        u, v, h = state.centre()
        self.origin = anchor + x * u + y * v + n * h
        rotation = Matrix((x, y, n)).transposed()
        self.rotation = rotation.to_euler()
        self.placed = True

    def preview(self, context, value):
        if self._cursor is None and self._base is None:
            return
        self._sync()
        self._show(context)

    def apply(self, context, value):
        if hasattr(self, "_placement") and self._placement.stage:
            self._sync()
        shape = self.shape(self._sizes())
        if self._preview_object is None:
            obj = document.create_object(context, shape, self.bl_label)
        else:
            obj = self._preview_object
            document.set_shape(obj, shape)
        self._place_object(obj)
        self._preview_object = None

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

    def snap_exclude(self):
        obj = getattr(self, "_preview_object", None)
        return (obj,) if obj else ()

    # --- pointer ------------------------------------------------------------
    def _face_under_mouse(self, context):
        """``(world point, world normal)`` of a flat face below the cursor."""
        origin, direction = scene_cache.ray(context.region, context.region_data, self._raw)
        bodies = [o for o in context.visible_objects
                  if document.has_shape(o) and o != self._preview_object]
        hit = scene_cache.cast(bodies, origin, direction)
        if hit is None:
            return None
        obj, triangle, point, _ = hit
        index = int(scene_cache.geometry(obj).tri_face[triangle])
        try:
            shape = document.get_shape(obj)
            if not ops.is_planar(shape, index):
                return None
            _, normal = ops.face_frame(shape, index)
        except KernelError:
            return None
        matrix = obj.matrix_world.to_3x3().inverted_safe().transposed()
        return point, (matrix @ Vector(normal)).normalized()

    def _on_base_plane(self, context, anchor):
        origin, direction = scene_cache.ray(context.region, context.region_data, self._raw)
        normal = self._frame[2]
        facing = direction.dot(normal)
        if abs(facing) < 1e-3:
            return None
        return origin + direction * ((anchor - origin).dot(normal) / facing)

    def _height_at(self, context, anchor):
        """Parameter of the point on the normal line closest to the mouse ray."""
        origin, direction = scene_cache.ray(context.region, context.region_data, self._raw)
        direction = direction.normalized()
        normal = self._frame[2]
        b = normal.dot(direction)
        if 1.0 - b * b < 0.02:  # looking down the normal: use vertical mouse motion
            return (self._raw[1] - self._start[1]) * self._world_per_pixel
        w = anchor - origin
        return (b * direction.dot(w) - normal.dot(w)) / (1.0 - b * b)

    def _locate(self, context):
        if context.region_data is None:
            return
        state = self._placement
        found = self.snap(context)
        point = Vector(found[1]) if found else None
        if state.stage == 0:
            face = self._face_under_mouse(context)
            plane = sketch.active_plane(context.scene)
            if face:
                built = planes.from_normal(tuple(face[0]), tuple(face[1]))
                self._frame = (Vector(built.x_axis), Vector(built.y_axis), Vector(built.normal))
                self._cursor = point or face[0]
            else:
                self._frame = (Vector(plane.x_axis), Vector(plane.y_axis), Vector(plane.normal))
                self._cursor = point or self._on_base_plane(context, Vector(plane.origin))
            return
        x, y, n = self._frame
        if state.wants_height:
            anchor = self._base
            if state.kind == "BOX":
                anchor = anchor + x * (state.side[0] * state.sizes["width"]) \
                    + y * (state.side[1] * state.sizes["depth"])
            if point is not None and found[0] not in ("grid", "face") \
                    and abs((point - anchor).dot(n)) > 1e-4:
                state.track(h=(point - self._base).dot(n))
            else:
                state.track(h=self._height_at(context, anchor))
            return
        point = point or self._on_base_plane(context, self._base)
        if point is not None:
            offset = point - self._base
            state.track(offset.dot(x), offset.dot(y))

    # --- events -------------------------------------------------------------
    def _text(self, context, name):
        previous, self.value_kind = self.value_kind, "LENGTH"
        typed, self._typed.text = self._typed.text, ""
        text = modal.ModalTool._value_text(self, context, self._placement.sizes[name])
        self.value_kind, self._typed.text = previous, typed
        return text

    def extra_fields(self):
        state = self._placement
        fields = [("Step", state.prompt)]
        context = bpy.context
        for name in self.dimensions:
            if name not in state.sizes or name not in LABELS:
                continue
            active = name == state.active
            text = self._typed.text + "_" if active and self._typed else self._text(context, name)
            fields.append((f"> {LABELS[name]}" if active else LABELS[name], text))
        return fields

    def _lock_typed(self, context):
        if not self._typed:
            return True
        previous, self.value_kind = self.value_kind, "LENGTH"
        value = self._typed_value(context)
        self.value_kind = previous
        if value is None:
            ui.say(f"'{self._typed.text}' is not a valid value", True)
            return False
        try:
            self._placement.lock(value)
        except InvalidInputError as exc:
            ui.say(str(exc), True)
            return False
        self._typed.clear()
        return True

    def _advance(self, context):
        state = self._placement
        if not self._lock_typed(context):
            return {"RUNNING_MODAL"}
        if state.stage == 0:
            if self._cursor is None:
                ui.say("The construction plane is seen edge-on: orbit the view", True)
                return {"RUNNING_MODAL"}
            self._base = self._cursor.copy()
        # Height is measured from where the previous click was, not from zero.
        self._start = self._raw
        if state.advance():
            return self._finish_placing(context)
        self._changed(context)
        return {"RUNNING_MODAL"}

    def _finish_placing(self, context):
        if not self._lock_typed(context):
            return {"RUNNING_MODAL"}
        if self._placement.stage == 0:
            if self._cursor is None:
                return self._abort(context)
            self._base = self._cursor.copy()
            self._placement.stage = 1
        return self._confirm(context)

    def _handle(self, context, event):
        kind = event.type
        if not self._state.running:
            return {"CANCELLED"}
        if kind == "TIMER":
            self._refresh(context)
            return {"PASS_THROUGH"}
        if kind in modal.NAVIGATION or (kind.startswith("NUMPAD_") and not event.unicode
                                        and kind != "NUMPAD_ENTER"):
            return {"PASS_THROUGH"}
        self._shift, self._ctrl = event.shift, event.ctrl
        if kind in ("MOUSEMOVE", "LEFT_CTRL", "RIGHT_CTRL"):
            if kind == "MOUSEMOVE":
                self._raw = (event.mouse_region_x, event.mouse_region_y)
                widget = self._widget(event)
                ui.hover = widget.id if widget else ""
            self._locate(context)
            self._dirty = True
            self._refresh(context)
            self._update_hud(context)
            context.area.tag_redraw()
            return {"RUNNING_MODAL"}
        if event.value not in {"PRESS", "DOUBLE_CLICK"}:
            return {"RUNNING_MODAL"}
        if kind == "LEFTMOUSE":
            if event.alt:
                return {"PASS_THROUGH"}
            widget = self._widget(event)
            if widget is not None:
                if widget.id == "confirm":
                    return self._finish_placing(context)
                if widget.id == "cancel":
                    return self._abort(context)
                return {"RUNNING_MODAL"}
            self._raw = (event.mouse_region_x, event.mouse_region_y)
            self._locate(context)
            return self._advance(context)
        if kind == "RIGHTMOUSE":
            return self._finish_placing(context)
        if kind in ("RET", "NUMPAD_ENTER", "SPACE"):
            return self._advance(context) if self._typed else self._finish_placing(context)
        if kind == "ESC":
            return self._abort(context)
        if kind == "TAB" and event.shift:
            ui.snap.enabled = not ui.snap.enabled
        elif kind == "TAB":
            if self._lock_typed(context):
                self._placement.next_field()
        elif kind == "BACK_SPACE":
            if self._typed:
                self._typed.backspace()
            else:
                self._placement.back()
                if self._placement.stage == 0:
                    self._base = None
        elif event.alt and kind in modal._SNAP_KEYS:
            ui.snap.toggle(modal._SNAP_KEYS[kind])
        else:
            self._typed.type(event.unicode)
        self._changed(context)
        return {"RUNNING_MODAL"}


class BDM_OT_add_box(PrimitiveTool, bpy.types.Operator):
    bl_idname = "bdm.add_box"
    bl_label = "Box"
    bl_description = "Add an exact B-rep box at the 3D cursor"
    kind = "BOX"
    dimensions = ("width", "depth", "height")

    width: length("Width", 2.0)
    depth: length("Depth", 2.0)
    height: length("Height", 2.0)

    def shape(self, sizes):
        return primitives.make_box(*sizes)


CLASSES = (BDM_OT_add_box,)

TOOL = Tool(
    id="PRM-001", label="Box", icon="box", group="Solid", operator=BDM_OT_add_box.bl_idname,
    availability=BDM_OT_add_box.poll, description="Click two corners, then the height", add_menu=True,
)
