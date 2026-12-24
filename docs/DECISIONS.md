# Decisions

| # | Decision | Why |
|---|---|---|
| 1 | `cadquery-ocp-novtk==8.0.1.1.0` plus its proxy, nothing else | Has a Windows cp311+ wheel without VTK; the proxy has no unconditional dependencies (checked in its PyPI metadata). |
| 2 | All OCP naming differences live in `core/ocp.py` | OCP 8 moved collections to `OCP.collections` and dropped `_s` from `TopoDS` casts. |
| 3 | B-rep stored as `bdm2:<checksum>:<base64(zlib(binary BREP))>`; `bdm1:` (ASCII) still read | Binary format with a schema prefix. The checksum stops damaged bytes reaching the kernel. Supersedes the Phase 0 format. |
| 4 | Undo/redo/load handlers only repair: rebuild a mesh whose `bdm_hash` differs | Blender restores property and mesh together, so this is normally a no-op. |
| 5 | Ids = TopExp traversal order | Deterministic across serialization. Not persistent across operations; see 12. |
| 6 | Weld tessellation by topology, not distance | No tolerance to tune; watertightness is testable. |
| 7 | B-rep units = Blender units; inputs use `DISTANCE` properties | Blender applies the scene unit scale to display and input. |
| 8 | `bdm/__init__.py` imports nothing at module level | Lets pytest import `bdm.core` without bpy. |
| 9 | Composite action shared by CI and Release | A release cannot skip or drift from the CI tests. |
| 10 | Newest 5.3 patch resolved at run time, SHA256 verified | No hardcoded patch number. Trade-off: a new patch can change CI behaviour. |
| 11 | Bundled Python version detected from Blender and passed to pip and setup-python | Avoids assuming 3.13. |
| 12 | Selection is carried by kernel history (`core/naming.py`); untraceable refs are dropped | A wrong face silently selected is worse than none. Limits are in the module docstring. |
| 13 | `Body` stores serialized text, not a `TopoDS_Shape` | OCCT handles are mutable; text makes bodies and results safe to keep. |
| 14 | Cache tessellation only (LRU of 32, key = content hash + quality), not shapes | Operations always get a fresh shape, so they cannot corrupt a cached one. |
| 15 | Custom corner normals from the exact surface; B-rep edges stay sharp | Tangent faces shade smoothly while edges remain visible. |
| 16 | Duplicates: oldest `session_uid` keeps the id; copies get `uuid5(old, name)` | Deterministic, so undo/redo reproduces it. Linked duplicates get their own mesh. |
| 17 | Uniform scale stays on the object; non-uniform scale is baked explicitly | Baking turns analytic surfaces into B-splines, so it must be the user's choice. |
| 18 | Phase 1 follows the task brief (kernel, bridge, persistence), not the older roadmap in FEATURES.md | The brief is newer. Selection, transform tools and the UI framework remain todo. Tool ids are unchanged. |
