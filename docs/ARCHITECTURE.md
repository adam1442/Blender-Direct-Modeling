# Architecture

```
ui ──┐
     ├─> tools ──> bridge ──> core ──> OCP
interaction ─┘       (bpy)     (no bpy)
```

| Layer | Contents |
|---|---|
| `core/` | `ocp` (version shim), `topology` (ids), `primitives`, `ops`, `measure`, `serialize`, `tessellate` |
| `bridge/` | `document`: B-rep string on object, mesh cache, id attributes |
| `tools/` | `registry` (the only tool list) and one module per tool |
| `interaction/` | `keymap` generated from the registry; picking and snapping later |
| `ui/` | N-panel toolbar generated from the registry |

## Invariants
- `core/` never imports bpy (enforced by a unit test).
- `obj["bdm_brep"]` is the truth; the mesh may be rebuilt from it at any time.
- Do all fallible work (operation, validation, serialize, tessellate) **before**
  touching Blender data.
- Mesh attributes: `bdm_face_id` (FACE), `bdm_edge_id` (EDGE, -1 = interior),
  `bdm_vertex_id` (POINT, -1 = not a B-rep vertex). Ids are 0-based.
- B-rep coordinates are object-local Blender units. Object transforms are not baked.

## Adding a tool
1. Kernel function in `core/`, with unit tests.
2. `tools/<name>.py` exposing `CLASSES` and `TOOL`.
3. Add the module to `tools/_modules()`. Toolbar and keymap follow automatically.
4. Extend `tests/blender/smoke.py` and `docs/FEATURES.md`.
