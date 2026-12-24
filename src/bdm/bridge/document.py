# SPDX-License-Identifier: GPL-3.0-or-later
"""The B-rep string on the object is the source of truth; the mesh is a cache."""

from array import array
import hashlib

import bpy

from ..core import serialize, tessellate, transform
from ..core.cache import LruCache, content_hash
from ..core.document import Body, BodyKind, Document, classify, new_id
from ..core.errors import SerializationError

PROP_BREP = "bdm_brep"
PROP_ID = "bdm_body_id"
PROP_KIND = "bdm_kind"
PROP_SCHEMA = "bdm_schema"
PROP_QUALITY = "bdm_quality"
MESH_HASH = "bdm_hash"  # on the mesh: hash of the B-rep it was built from
MESH_COORDS = "bdm_coords"  # hash of the vertex positions as written
MESH_EDITED = "bdm_edited"  # set when the mesh no longer follows the B-rep
ATTR_FACE = "bdm_face_id"
ATTR_EDGE = "bdm_edge_id"
ATTR_VERTEX = "bdm_vertex_id"

mesh_cache = LruCache(32)


def scene_quality(context):
    return getattr(context.scene, "bdm_quality", "NORMAL")


def _mesh_data(text, quality):
    # Always built from the stored data, so equal text gives equal vertex order.
    def build():
        return tessellate.tessellate(serialize.from_string(text), quality=quality)

    return mesh_cache.get((content_hash(text), quality), build)


def _set_attribute(mesh, name, kind, domain, values):
    existing = mesh.attributes.get(name)
    if existing is not None:
        mesh.attributes.remove(existing)
    attribute = mesh.attributes.new(name, type=kind, domain=domain)
    attribute.data.foreach_set("value", values)


def write_mesh(mesh, data, digest):
    mesh.clear_geometry()
    mesh.from_pydata(data.vertices, data.loose_edges, data.triangles, shade_flat=False)
    edge_ids = [
        data.edge_ids.get(tuple(sorted(edge.vertices)), -1) for edge in mesh.edges
    ]
    _set_attribute(mesh, ATTR_FACE, "INT", "FACE", data.face_ids)
    _set_attribute(mesh, ATTR_EDGE, "INT", "EDGE", edge_ids)
    _set_attribute(mesh, ATTR_VERTEX, "INT", "POINT", data.vertex_ids)
    _set_attribute(mesh, "sharp_edge", "BOOLEAN", "EDGE", [i >= 0 for i in edge_ids])
    mesh.update()
    if data.triangles and len(mesh.loops) == len(data.corner_normals):
        mesh.normals_split_custom_set(data.corner_normals)
    mesh[MESH_HASH] = digest
    mesh[MESH_COORDS] = _coords_hash(_coords(mesh))
    if MESH_EDITED in mesh:
        del mesh[MESH_EDITED]


def _coords(mesh):
    values = array("f", bytes(12 * len(mesh.vertices)))
    mesh.vertices.foreach_get("co", values)
    return values


def _coords_hash(values):
    return hashlib.sha256(values.tobytes()).hexdigest()[:16]


def has_shape(obj):
    return obj is not None and obj.type == "MESH" and PROP_BREP in obj


def get_shape(obj):
    """A fresh shape each call, so operations can never corrupt a cached one."""
    if not has_shape(obj):
        raise SerializationError("The object has no B-rep data")
    return serialize.from_string(obj[PROP_BREP])


def prepare(shape, quality="NORMAL"):
    """Do all fallible work before any Blender data is touched."""
    kind = classify(shape)
    text = serialize.to_string(shape)
    return text, kind, quality, _mesh_data(text, quality)


def commit(obj, prepared):
    text, kind, quality, data = prepared
    if obj.data.users > 1:  # do not change linked duplicates behind their back
        obj.data = obj.data.copy()
    write_mesh(obj.data, data, content_hash(text))
    obj[PROP_BREP] = text
    obj[PROP_KIND] = kind.value
    obj[PROP_QUALITY] = quality
    obj[PROP_SCHEMA] = serialize.SCHEMA_VERSION


def set_shape(obj, shape, quality=None):
    commit(obj, prepare(shape, quality or obj.get(PROP_QUALITY, "NORMAL")))


def create_object(context, shape, name):
    prepared = prepare(shape, scene_quality(context))
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    commit(obj, prepared)
    obj[PROP_ID] = new_id()
    context.collection.objects.link(obj)
    obj.location = context.scene.cursor.location
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    return obj


def is_stale(obj):
    mesh = obj.data
    return (
        mesh.get(MESH_HASH) != content_hash(obj[PROP_BREP])
        or mesh.attributes.get(ATTR_FACE) is None
    )


def rebuild(obj, quality=None):
    """Re-create the display mesh from the B-rep. The B-rep is not rewritten."""
    if not has_shape(obj):
        raise SerializationError("The object has no B-rep data")
    text = obj[PROP_BREP]
    quality = quality or obj.get(PROP_QUALITY, "NORMAL")
    data = _mesh_data(text, quality)
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    write_mesh(obj.data, data, content_hash(text))
    obj[PROP_QUALITY] = quality


def absorb_mesh_transform(obj):
    """Follow a transform Blender applied to the mesh (Object > Apply).

    Returns True if the B-rep was updated. Any other mesh edit is left alone and
    flagged; the B-rep stays the truth and Rebuild Mesh restores the display.
    """
    mesh = obj.data
    if is_stale(obj):
        return False
    values = _coords(mesh)
    digest = _coords_hash(values)
    if digest == mesh.get(MESH_COORDS):
        return False
    quality = obj.get(PROP_QUALITY, "NORMAL")
    reference = _mesh_data(obj[PROP_BREP], quality).vertices
    current = [tuple(values[i:i + 3]) for i in range(0, len(values), 3)]
    fit = transform.fit_affine(reference, current)
    if fit is None:
        mesh[MESH_EDITED] = True
        return False
    matrix, translation = fit
    identity = all(
        abs(matrix[r][c] - (r == c)) < 1e-6 for r in range(3) for c in range(3)
    )
    if identity and max(map(abs, translation)) < 1e-6:
        return False
    set_shape(obj, transform.apply_affine(get_shape(obj), matrix, translation))
    return True


def collect_document(objects):
    """Core document snapshot of the given Blender objects."""
    document = Document()
    for obj in objects:
        if has_shape(obj):
            body = Body(obj.get(PROP_ID, ""), obj.name, BodyKind(obj.get(PROP_KIND, "solid")), obj[PROP_BREP])
            document = document.add_body(body)
    return document


def preview_mesh(obj, shape):
    """Show ``shape`` coarsely without touching the stored geometry.

    ``rebuild`` restores the real mesh; load and undo handlers would too.
    """
    write_mesh(obj.data, tessellate.tessellate(shape, quality="DRAFT"), "preview")
