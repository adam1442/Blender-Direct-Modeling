# SPDX-License-Identifier: GPL-3.0-or-later
"""The B-rep string on the object is the source of truth; the mesh is a cache.

Both are ordinary Blender data, so save/load and undo/redo restore them
together and no handler or Python-side cache is needed.
"""

import bpy

from ..core import serialize, tessellate
from ..core.errors import KernelError

PROP_BREP = "bdm_brep"
ATTR_FACE = "bdm_face_id"
ATTR_EDGE = "bdm_edge_id"
ATTR_VERTEX = "bdm_vertex_id"


def _set_attribute(mesh, name, kind, domain, values):
    existing = mesh.attributes.get(name)
    if existing is not None:
        mesh.attributes.remove(existing)
    attribute = mesh.attributes.new(name, type=kind, domain=domain)
    attribute.data.foreach_set("value", values)


def write_mesh(mesh, data):
    mesh.clear_geometry()
    mesh.from_pydata(data.vertices, [], data.triangles, shade_flat=False)
    edge_ids = [
        data.edge_ids.get(tuple(sorted(edge.vertices)), -1) for edge in mesh.edges
    ]
    _set_attribute(mesh, ATTR_FACE, "INT", "FACE", data.face_ids)
    _set_attribute(mesh, ATTR_EDGE, "INT", "EDGE", edge_ids)
    _set_attribute(mesh, ATTR_VERTEX, "INT", "POINT", data.vertex_ids)
    _set_attribute(mesh, "sharp_edge", "BOOLEAN", "EDGE", [i >= 0 for i in edge_ids])
    mesh.update()


def has_shape(obj):
    return obj is not None and obj.type == "MESH" and PROP_BREP in obj


def get_shape(obj):
    if not has_shape(obj):
        raise KernelError("The object has no B-rep data")
    return serialize.from_string(obj[PROP_BREP])


def set_shape(obj, shape):
    """Replace the object's geometry. Everything that can fail happens first."""
    text = serialize.to_string(shape)
    data = tessellate.tessellate(shape)
    if obj.data.users > 1:  # do not change linked duplicates behind their back
        obj.data = obj.data.copy()
    write_mesh(obj.data, data)
    obj[PROP_BREP] = text


def create_object(context, shape, name):
    text = serialize.to_string(shape)
    data = tessellate.tessellate(shape)
    mesh = bpy.data.meshes.new(name)
    write_mesh(mesh, data)
    obj = bpy.data.objects.new(name, mesh)
    obj[PROP_BREP] = text
    context.collection.objects.link(obj)
    obj.location = context.scene.cursor.location
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    return obj
