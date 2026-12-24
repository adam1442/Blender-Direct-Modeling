# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep bodies consistent across load, undo, redo and Blender duplication."""

import bpy
from bpy.app.handlers import persistent

from ..core.document import derived_id, new_id
from ..core.errors import KernelError
from . import document

_known = set()  # session_uid of every body whose id has been checked


def _bodies():
    return [o for o in bpy.data.objects if o.library is None and document.has_shape(o)]


def ensure_unique_ids():
    """Give duplicated objects their own body id and mesh. Returns those changed."""
    seen, changed = set(), []
    # The lowest session_uid is the oldest object, which keeps its id.
    bodies = sorted(_bodies(), key=lambda o: o.session_uid)
    taken = {o.get(document.PROP_ID) for o in bodies}
    for obj in bodies:
        body_id = obj.get(document.PROP_ID)
        if not body_id:
            obj[document.PROP_ID] = new_id()
        elif body_id in seen:
            fresh, attempt = derived_id(body_id, obj.name), 0
            while fresh in seen or fresh in taken:
                attempt += 1
                fresh = derived_id(body_id, f"{obj.name}#{attempt}")
            obj[document.PROP_ID] = fresh
            if obj.data.users > 1 and obj.mode == "OBJECT":
                obj.data = obj.data.copy()
            changed.append(obj)
        seen.add(obj[document.PROP_ID])
    _known.clear()
    _known.update(o.session_uid for o in bodies)
    return changed


def _absorb(obj):
    try:
        if obj.mode == "OBJECT":
            document.absorb_mesh_transform(obj)
    except KernelError as exc:
        print(f"BDM: could not follow the mesh transform of '{obj.name}': {exc}")


def refresh():
    """Rebuild any mesh that no longer matches its B-rep."""
    for obj in _bodies():
        try:
            if obj.mode != "OBJECT":
                continue
            if document.is_stale(obj):
                document.rebuild(obj)
            else:
                document.absorb_mesh_transform(obj)
        except KernelError as exc:
            print(f"BDM: could not rebuild '{obj.name}': {exc}")


@persistent
def _on_load(*_args):
    document.mesh_cache.clear()
    ensure_unique_ids()
    refresh()


@persistent
def _on_undo_redo(*_args):
    ensure_unique_ids()
    refresh()


@persistent
def _on_depsgraph(_scene, depsgraph):
    # Runs very often: only look at the objects this update actually touched.
    unknown, reshaped = False, []
    for update in depsgraph.updates:
        if not isinstance(update.id, bpy.types.Object):
            continue
        obj = update.id.original
        if obj.library is not None or not document.has_shape(obj):
            continue
        unknown = unknown or obj.session_uid not in _known
        if update.is_updated_geometry:
            reshaped.append(obj)
    if unknown:
        ensure_unique_ids()
    for obj in reshaped:
        _absorb(obj)


def _handlers():
    handlers = bpy.app.handlers
    return (
        (handlers.load_post, _on_load),
        (handlers.undo_post, _on_undo_redo),
        (handlers.redo_post, _on_undo_redo),
        (handlers.depsgraph_update_post, _on_depsgraph),
    )


def register():
    _known.clear()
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
