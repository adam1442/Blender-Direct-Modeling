# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep bodies consistent across load, undo, redo and Blender duplication."""

import bpy
from bpy.app.handlers import persistent

from ..core.document import derived_id, new_id
from ..core.errors import KernelError
from . import document

_object_count = -1


def _bodies():
    return [o for o in bpy.data.objects if o.library is None and document.has_shape(o)]


def ensure_unique_ids():
    """Give duplicated objects their own body id and mesh. Returns those changed."""
    seen, changed = set(), []
    # The lowest session_uid is the oldest object, which keeps its id.
    for obj in sorted(_bodies(), key=lambda o: o.session_uid):
        body_id = obj.get(document.PROP_ID)
        if not body_id:
            obj[document.PROP_ID] = new_id()
        elif body_id in seen:
            obj[document.PROP_ID] = derived_id(body_id, obj.name)
            if obj.data.users > 1 and obj.mode == "OBJECT":
                obj.data = obj.data.copy()
            changed.append(obj)
        seen.add(obj[document.PROP_ID])
    return changed


def refresh():
    """Rebuild any mesh that no longer matches its B-rep."""
    for obj in _bodies():
        try:
            if obj.mode == "OBJECT" and document.is_stale(obj):
                document.rebuild(obj)
        except KernelError as exc:
            print(f"BDM: could not rebuild '{obj.name}': {exc}")


@persistent
def _on_load(*_args):
    global _object_count
    document.mesh_cache.clear()
    ensure_unique_ids()
    refresh()
    _object_count = len(bpy.data.objects)


@persistent
def _on_undo_redo(*_args):
    ensure_unique_ids()
    refresh()


@persistent
def _on_depsgraph(*_args):
    # Runs very often, so only react when the number of objects changes.
    global _object_count
    count = len(bpy.data.objects)
    if count != _object_count:
        _object_count = count
        ensure_unique_ids()


def _handlers():
    handlers = bpy.app.handlers
    return (
        (handlers.load_post, _on_load),
        (handlers.undo_post, _on_undo_redo),
        (handlers.redo_post, _on_undo_redo),
        (handlers.depsgraph_update_post, _on_depsgraph),
    )


def register():
    global _object_count
    _object_count = -1
    bpy.types.Scene.bdm_quality = bpy.props.EnumProperty(
        name="Mesh Quality",
        description="Display tessellation for new and rebuilt bodies",
        items=(
            ("DRAFT", "Draft", "Coarse and fast"),
            ("NORMAL", "Normal", "Balanced"),
            ("FINE", "Fine", "Smooth and slower"),
        ),
        default="NORMAL",
    )
    for target, function in _handlers():
        if function not in target:
            target.append(function)


def unregister():
    for target, function in _handlers():
        if function in target:
            target.remove(function)
    del bpy.types.Scene.bdm_quality
    document.mesh_cache.clear()
