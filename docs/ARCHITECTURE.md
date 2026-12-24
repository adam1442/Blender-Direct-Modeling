# Architecture

```
ui ──┐
     ├─> tools ──> bridge ──> core ──> OCP
interaction ─┘     (bpy)     (no bpy)
```

| Layer | Contents |
|---|---|
| `core/` | `document` (bodies, planes, results), `errors`, `serialize`, `topology`, `naming`, `primitives`, `ops`, `transform`, `measure`, `tessellate`, `cache`, `ocp` |
| `bridge/` | `document` (object storage, mesh cache, id attributes), `sync` (load, undo, redo, duplicate) |
| `tools/` | `registry` (the only tool list) and one module per tool family |
| `interaction/` | `mode` (enter/restore), `router`, `modal` (tool base), `picking`, `numeric`, `keymap`, `state` |
| `ui/` | `layout` (pure), `draw` (gpu/blf), `panel`, generated `icons_data` |

## Invariants
- `core/` never imports bpy (enforced by a unit test).
- `obj["bdm_brep"]` is the truth; the mesh may be rebuilt from it at any time.
- Do all fallible work (operation, validation, serialize, tessellate) **before** touching Blender data.
- Object properties: `bdm_brep`, `bdm_body_id`, `bdm_kind`, `bdm_schema`, `bdm_quality`. Mesh property: `bdm_hash`.
- Mesh attributes: `bdm_face_id` (FACE), `bdm_edge_id` (EDGE, -1 = interior), `bdm_vertex_id` (POINT, -1 = not a B-rep vertex). Ids are 0-based.

## Transform rule
B-rep coordinates are object-local Blender units; `world = matrix_world @ local`.
- Location, rotation, uniform scale: stay on the object. Kernel operations convert
  world lengths with `core.transform.local_length`.
- Non-uniform or mirrored scale: kernel operations must refuse until **Apply Scale**
  has baked it into the B-rep.
- Blender's own Object → Apply is **not** supported: it moves mesh vertices but not
  the B-rep, and Rebuild Mesh will discard that change.
- Shear from parenting and delta transforms is not handled.

## Adding a tool
1. Kernel function in `core/`, with unit tests.
2. `tools/<name>.py`: a `ShapeTool`/`ModalTool` operator, `CLASSES` and `TOOL` (or `TOOLS`); add an icon in `scripts/make_icons.py`.
3. Add the name to `tools.MODULES`. Toolbar, keys, search and panel follow.
   Do not name attributes after `bpy.types.Operator` properties (e.g. `options`).
4. Extend `tests/blender/` and `docs/FEATURES.md`.

## Phase 1 data flow
`core` shape → `serialize` (truth, `obj["bdm_brep"]`) → `tessellate` (cached by hash +
quality) → mesh. `bridge/sync.py` keeps ids unique and meshes consistent after load, undo,
redo, duplicate, append and Blender's Apply Transforms.

Object properties: `bdm_brep`, `bdm_body_id`, `bdm_kind`, `bdm_quality`, `bdm_schema`.
Mesh properties: `bdm_hash`, `bdm_coords`, `bdm_edited`.
