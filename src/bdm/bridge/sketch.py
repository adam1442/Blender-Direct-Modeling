# SPDX-License-Identifier: GPL-3.0-or-later
"""Sketch curves, construction planes and derived region faces in Blender data.

Curve objects are ordinary BDM wire bodies. Region faces are *derived*: one
object per plane, rebuilt whenever the curves change.
"""

import json

import bpy

from ..core import curves, planes, regions, transform
from ..core.cache import content_hash
from ..core.document import WORLD_PLANES
from ..core.errors import KernelError
from . import document

PROP_PLANE = "bdm_plane"                # on curves: the plane they were drawn on
PROP_CONSTRUCTION = "bdm_construction"  # on curves: ignored by region detection
PROP_SPLINE = "bdm_spline"              # "through" or "control"
PROP_REGIONS = "bdm_regions"            # on region objects: plane key
SCENE_ACTIVE = "bdm_active_plane"
SCENE_PLANES = "bdm_planes"
SCENE_GRID = "bdm_grid"
SCENE_SIGNATURE = "bdm_region_signature"


def _id_value(owner, name, default=None):
    return owner[name] if name in owner.keys() else default


# --- planes -------------------------------------------------------------------
def active_plane(scene):
    text = _id_value(scene, SCENE_ACTIVE)
    return planes.loads(text) if text else WORLD_PLANES[0]


def stored_planes(scene):
    try:
        return [planes.loads(t) for t in json.loads(_id_value(scene, SCENE_PLANES, "[]"))]
    except (ValueError, TypeError):
        return []


def set_active_plane(scene, plane):
    scene[SCENE_ACTIVE] = planes.dumps(plane)
    if not plane.id.startswith("world-"):
        known = stored_planes(scene)
        if planes.key(plane) not in [planes.key(p) for p in known]:
            scene[SCENE_PLANES] = json.dumps([planes.dumps(p) for p in known + [plane]])


def grid_visible(scene):
    return bool(_id_value(scene, SCENE_GRID, True))


# --- curves -------------------------------------------------------------------
def is_curve(obj):
    return document.has_shape(obj) and obj.get(document.PROP_KIND) == "wire"


def is_construction(obj):
    return bool(obj.get(PROP_CONSTRUCTION))


def curve_objects(context):
    return [o for o in context.visible_objects if is_curve(o)]


def _parts(obj):
    matrix = obj.matrix_world
    linear = tuple(tuple(matrix[r][c] for c in range(3)) for r in range(3))
    return linear, tuple(matrix.translation)


def world_shape(obj):
    return transform.apply_affine(document.get_shape(obj), *_parts(obj), "Curve")


def world_edges(obj):
    return curves.edges_of(world_shape(obj))


def object_plane(context, obj, wire=None):
    """The plane to edit a curve in; ``wire`` is its world geometry."""
    wire = wire or world_shape(obj)
    active = active_plane(context.scene)
    stored = planes.loads(obj[PROP_PLANE]) if PROP_PLANE in obj else None
    candidates = [p for p in (stored, active) if p is not None]
    for plane in candidates + list(WORLD_PLANES):
        if all(regions.in_plane(e, plane) for e in curves.edges_of(wire)):
            return plane
    found = curves.find_plane(wire)
    return planes.from_normal(*found) if found else active


def _local(obj, shape):
    matrix = obj.matrix_world.inverted_safe()
    linear = tuple(tuple(matrix[r][c] for c in range(3)) for r in range(3))
    return transform.apply_affine(shape, linear, tuple(matrix.translation), "Curve")


def create_curve(context, wire, name, plane=None, construction=False, spline=""):
    """A new curve object for a wire given in world coordinates."""
    obj = document.create_object(context, wire, name)
    obj.location = (0.0, 0.0, 0.0)  # sketch geometry is stored in place
    if plane is not None:
        obj[PROP_PLANE] = planes.dumps(plane)
    if construction:
        obj[PROP_CONSTRUCTION] = True
    if spline:
        obj[PROP_SPLINE] = spline
    context.view_layer.update()
    return obj


def remove_object(obj):
    mesh = obj.data
    bpy.data.objects.remove(obj)
    if not mesh.users:
        bpy.data.meshes.remove(mesh)


def prepare_curve(obj, wires):
    """Fallible part of replacing a curve's geometry with world ``wires``."""
    if not wires:
        return None
    shape = wires[0] if len(wires) == 1 else curves.compound(wires)
    return document.prepare(_local(obj, shape), obj.get(document.PROP_QUALITY, "NORMAL"))


def commit_curves(changes):
    """``[(obj, prepared or None)]``; None removes the object."""
    for obj, prepared in changes:
        if prepared is None:
            remove_object(obj)
        else:
            document.commit(obj, prepared)


# --- regions ------------------------------------------------------------------
def region_objects(scene):
    return [o for o in scene.objects if PROP_REGIONS in o and document.has_shape(o)]


def _signature(objects, stored):
    # The body id makes an identical curve drawn again count as a change.
    items = sorted(
        o.get(document.PROP_ID, "") + content_hash(o[document.PROP_BREP])
        + repr([round(v, 5) for row in o.matrix_world for v in row]) for o in objects)
    return content_hash("|".join(items + [repr(planes.key(p)) for p in stored]))


def refresh_regions(context, force=False):
    """Make the region faces match the visible curves. Returns the face count."""
    scene = context.scene
    context.view_layer.update()
    sources = [o for o in curve_objects(context) if not is_construction(o)]
    stored = stored_planes(scene) + [active_plane(scene)]
    existing = region_objects(scene)
    signature = _signature(sources, stored)
    moved = any(o.matrix_world != o.matrix_world.Identity(4) for o in existing)
    if not force and not moved and signature == _id_value(scene, SCENE_SIGNATURE):
        return sum(len(o.data.polygons) > 0 for o in existing)

    edges, candidates = [], list(WORLD_PLANES) + stored
    for obj in sources:
        try:
            wire = world_shape(obj)
        except KernelError as exc:
            print(f"BDM: {obj.name} is ignored by region detection: {exc}")
            continue
        edges += curves.edges_of(wire)
        if PROP_PLANE in obj:
            candidates.append(planes.loads(obj[PROP_PLANE]))
        found = curves.find_plane(wire)
        if found:
            candidates.append(planes.from_normal(*found))

    results, total = {}, 0
    for plane in candidates:
        key = repr(planes.key(plane))
        if key in results:
            continue
        faces = regions.find_regions(edges, plane)
        results[key] = curves.compound(faces) if faces else None
        total += len(faces)

    old, extra = {}, []
    for obj in sorted(existing, key=lambda o: o.session_uid):
        if old.setdefault(obj[PROP_REGIONS], obj) != obj:  # a duplicated region object
            extra.append(obj)
    selected, active = list(context.selected_objects), context.view_layer.objects.active
    for key, shape in results.items():
        obj = old.pop(key, None)
        if shape is None:
            if obj is not None:
                old[key] = obj
            continue
        if obj is None:
            obj = document.create_object(context, shape, "Sketch Region")
            obj.location = (0.0, 0.0, 0.0)
            obj[PROP_REGIONS] = key
            obj.select_set(False)
        else:
            obj.matrix_world.identity()
            document.set_shape(obj, shape)
    stale = list(old.values()) + extra
    selected = [o for o in selected if o not in stale]
    if active in stale:
        active = None
    for obj in stale:
        remove_object(obj)
    context.view_layer.update()  # drop removed objects from the view layer
    for obj in context.view_layer.objects:
        if obj is not None:
            obj.select_set(obj in selected)
    context.view_layer.objects.active = active
    scene[SCENE_SIGNATURE] = signature
    context.view_layer.update()
    return total


def after_edit(context):
    """Called after every confirmed operation; never makes the operation fail."""
    scene = context.scene
    if SCENE_SIGNATURE not in scene.keys() and not curve_objects(context):
        return
    try:
        refresh_regions(context)
    except (KernelError, RuntimeError) as exc:
        from ..interaction.state import ui

        print(f"BDM: region detection failed: {exc}")
        ui.say(f"Regions could not be updated: {exc}", True)
