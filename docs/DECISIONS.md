# Decisions

| # | Decision | Why |
|---|---|---|
| 1 | `cadquery-ocp-novtk==8.0.1.1.0` plus its proxy, nothing else | Has a Windows cp311+ wheel without VTK; the proxy has no unconditional dependencies (checked in its PyPI metadata). |
| 2 | All OCP naming differences live in `core/ocp.py` | OCP 8 moved collections to `OCP.collections` and dropped `_s` from `TopoDS` casts. |
| 3 | B-rep stored as `bdm1:` + base64(zlib(BREP text)) in an object property | Survives save/load and undo as ordinary ID data; the prefix allows format migration. |
| 4 | No undo handler or shape cache yet | Mesh and property are restored together by Blender. Add a cache only when profiling requires it. |
| 5 | Ids = TopExp traversal order | Deterministic across serialization. Not persistent across operations; persistent naming needs OCCT history (Phase 4/5). |
| 6 | Weld tessellation by topology, not distance | No tolerance to tune; watertightness is testable. |
| 7 | B-rep units = Blender units; inputs use `DISTANCE` properties | Blender applies the scene unit scale to display and input. |
| 8 | `bdm/__init__.py` imports nothing at module level | Lets pytest import `bdm.core` without bpy. |
| 9 | Composite action shared by CI and Release | A release cannot skip or drift from the CI tests. |
| 10 | Newest 5.3 patch resolved at run time, SHA256 verified | No hardcoded patch number. Trade-off: a new patch can change CI behaviour. |
| 11 | Bundled Python version detected from Blender and passed to pip and setup-python | Avoids assuming 3.13. |
