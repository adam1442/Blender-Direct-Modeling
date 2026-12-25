# Adding a tool

Every interactive tool is a Blender operator built on `interaction/modal.py`.
The base class gives you the life cycle, typed input, gizmo drags, snapping, the
HUD, error handling and one undo step. You write the geometry.

## Steps
1. **Kernel function** in `core/` (no `bpy`). Return a new shape, validate it, and
   raise a `core.errors.KernelError` subclass with a message a user understands.
   Add unit tests.
2. **Module** `tools/<name>.py` with the operator, `CLASSES` and `TOOL` (or `TOOLS`).
3. Add the module name to `tools.MODULES`. Toolbar, keys, search and panel follow.
4. Add an icon with the same name in `scripts/make_icons.py`, then run it.
5. Test `execute` in `tests/blender/`, modal input in `tests/gui/interaction.py`.

## Which base class
| Base | Use for | You implement |
|---|---|---|
| `ShapeTool` | replaces body geometry | `prepare`, `compute(context, value) -> [(obj, shape)]` |
| `FaceDistanceTool` | a distance along a face normal (arrow gizmo included) | `prepare` + `set_pivot`, `compute` |
| `TransformTool` | moves whole bodies, with pivot choice and handle drags | `preview`, `apply`, `fold`, `gizmo` |
| `ModalTool` | anything else (for example sketching) | `prepare`, `preview`, `apply`, `restore` |

```python
class BDM_OT_thing(ShapeTool, bpy.types.Operator):
    bl_idname = "bdm.thing"
    bl_label = "Thing"
    bl_description = "What it does"

    def prepare(self, context):
        super().prepare(context)
        self.targets = require_faces(context, "thing")   # raises InvalidInputError

    def compute(self, context, value):                   # must not touch Blender data
        return [(obj, ops.thing(document.get_shape(obj), ids, self.local(obj, value)))
                for obj, ids in self.targets]

CLASSES = (BDM_OT_thing,)
TOOL = Tool("ID-001", "Thing", "thing", "Modify", "bdm.thing", hotkey={"type": "T"},
            availability=object_mode, description="One line")
```

## Life cycle (`interaction/tool_state.py`)
```
IDLE -> ACTIVE <-> DRAGGING (gizmo handle held)
               <-> PICKING  (begin_pick: choose a point with snapping)
ACTIVE/DRAGGING/PICKING -> CONFIRMED | CANCELLED | FAILED
```
| Hook | Called | Rules |
|---|---|---|
| `prepare` | once, before anything | raise `KernelError` if the selection cannot work |
| `preview(value)` | throttled while the value changes | coarse and reversible; never write `bdm_brep` |
| `apply(value)` | on confirm, and from `execute` | do all fallible work before changing Blender data |
| `restore` | before cancel / after a failed preview | undo the preview; safe to call twice |
| `discard` | only when not confirmed | delete anything `prepare` created |
| `value_from_mouse(mouse)` | mouse follows, or a handle is dragged | `mouse` already includes Shift precision |
| `gizmo()` | after each change | return handles from `interaction/gizmo_math.py` |
| `drag_start(handle)` / `drag_end` | handle pressed / released | |
| `key(event)` | before typed input | return True if consumed |
| `hud_options` / `hud_option` | panel buttons | |
| `point_picked(point)` | after `begin_pick` | |

Class attributes: `value_kind` (`LENGTH`, `ANGLE`, `FACTOR`, `None`), `value_name`,
`hint`, `follow_mouse`, `uses_snap` (then call `self.snap(context)`), `grab_key`
(TransformTool).

## Traps
- Never name an attribute after a `bpy.types.Operator` property (`options`, `layout`...).
- Blender remembers operator properties between runs. Mark one-off values `SKIP_SAVE`.
- Handles can only be grabbed while `follow_mouse` is False, so that a click always
  confirms a tool that follows the mouse.
- Unit letters typed after a number go to the value, not to your `key`.

## Tools that add or remove bodies
Subclass `tools/common.ChangeTool`. `compute` returns `[Change(target or None, shape, ...)]`
without touching Blender data and sets `self.consumed` to bodies the operation uses up.
Preview, cancel and the single undo step are handled for you.
