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
| 19 | Volume uses adaptive integration (`Eps` = 1e-7) | The fixed-order default was about 1 % wrong on rational B-splines. |
| 20 | Object > Apply is absorbed: fit an affine map from the reference tessellation to the moved mesh, apply it to the B-rep | Without it the next rebuild would silently undo the user's Apply. Only exact fits are accepted. |
| 21 | Meshes are always tessellated from the stored text | Equal text gives equal vertex order, which the affine fit relies on. |
| 22 | The depsgraph handler looks only at updated objects | Cheaper than scanning on each update, and catches add plus delete in one step (object count unchanged). |
| 23 | Upstream license texts are kept in `src/bdm/licenses/` | The bundled wheels ship none. |
| 24 | `scripts/test_local_linux.sh` builds a throw-away linux-x64 package | Fast feedback for agents. The product stays Windows only and CI is the proof. |
| 25 | The mode is one modal router that passes through all it does not own; no keyconfig is edited | Nothing to restore or corrupt in the user's keymap, and navigation keeps working. |
| 26 | A timer calls `wm.save_auto_save` while the mode runs | Blender postpones autosave as long as any modal operator runs. |
| 27 | Each tool is its own modal operator with an equivalent `execute` | Native single undo step, and headless CI can run every operation. |
| 28 | Live preview writes a DRAFT mesh; the stored B-rep changes only on confirm | Cancel is a rebuild from the truth; load/undo handlers repair a lost preview. |
| 29 | Layout and hit testing are pure (`ui/layout.py`) | Unit-testable without a GPU. |
| 30 | Sub-selection is kept in memory, each ref stamped with the body's B-rep hash | Stale ids are ignored; after undo the selection is valid again. |
| 31 | The host view is tracked by its `SpaceView3D`, not its area | Maximizing swaps area data. |
| 32 | Only the host view's settings change; theme and preferences are never written | Restore stays small and exact. Snapshot is also stored on the scene for recovery, and saved files get the original settings. |
| 33 | Axis scale follows body axes and bakes into the B-rep; uniform scale stays on the object | World-axis non-uniform scale of a rotated body is a shear. |
| 34 | Planarity is tested geometrically | Baked scaling stores flat faces as B-splines. |

## Transform rule
B-rep coordinates are object-local Blender units; `world = matrix_world @ local`.
Location, rotation and uniform scale stay on the object. Kernel operations convert world
lengths with `transform.local_length`, which refuses non-uniform scale until the user runs
Apply Scale (or Blender's Apply Scale).
| 34 | Picking uses our own per-body `BVHTree` and numpy projection, cached by B-rep hash | Local coordinates survive transforms; `scene.ray_cast` cannot do edge or vertex tolerance. |
| 35 | Occlusion tolerance scales with body size, not ray length | Orthographic rays start far away; a length-based tolerance let hidden faces through. |
| 36 | Box/lasso: left to right = fully inside, right to left = touching | Common CAD convention; one gesture for both. |
| 37 | Point snaps come from the exact B-rep; edge and face snaps are found on the mesh, then projected exactly | Precise results without ray casting the kernel on every mouse move. |
| 38 | In transforms, grid snapping rounds the base point along the free axes | Casting onto the ground plane pinned every Z drag to 0. Grid steps are 1-2-5. |
| 39 | Transforms are gizmo-first in the mode (nothing moves until a handle, axis key or the tool key again) | A gizmo that chases the cursor cannot be clicked. Plasticity-like; differs from Blender's G. |
| 40 | Handles are grabbable only while the value does not follow the mouse | Otherwise a confirm click lands on the handle. |
| 41 | A finished drag stays "live": typing replaces it, the next drag folds it in | Drag roughly, then type the exact value, in one undo step. |
| 42 | Typed values are parsed by our own dimensional parser, never `eval` | Units and safety: `2*10mm` is 20 mm, `10mm+5` adds default units. |
| 43 | Double-click is also timed by the router | Simulated events carry no `DOUBLE_CLICK`, so tests could not cover it otherwise. |
| 44 | Axis scale bakes about the chosen pivot in body axes | Same transform rule as before, now pivot-aware and previewed exactly. |
| 45 | GUI tests use `event_simulate` under Xvfb and stay outside CI | Windows runners have no GPU. |
| 46 | Sketch curves are ordinary wire bodies at identity transform; the plane is stored as `bdm_plane` | Persistence, undo, transforms and picking already work for bodies. |
| 47 | Region faces are derived sheet objects, one per plane, rebuilt after each operation from a content signature | They are selectable with the existing face picking and cannot drift from the curves. |
| 48 | Regions: general fuse with a large planar face, prune dangling edges and bridges | Handles crossings, T joints and nested holes without a hand-written planar graph. |
| 49 | Trim finds cuts with the general fuse; new segments are built from the original curve | Robust for tangency and overlap; exact geometry is kept and seam splits are not introduced. |
| 50 | Circle offsets are computed analytically and inward offsets are bounded before calling OCCT | `BRepOffsetAPI_MakeOffset` segfaulted on an oversized inward circle offset. |
| 51 | Modal previews draw overlay polylines; Blender data changes only on confirm | Cheap on a weak PC, one undo step, and cancel cannot damage geometry. |
| 52 | Through-point splines get a knot at every passage point | Points can be read back from the B-rep, so no separate copy can go stale. |
| 53 | Live-dimension logic is bpy-free (`interaction/sketch_state.py`) | It can be unit tested in CI, which cannot drive a window. |
| 54 | Booleans diagnose by result (volume, solid count, gap) plus `BRepAlgoAPI_Check` | This OCP build exposes no `HasErrors`, and OCCT often "succeeds" with an empty or unchanged shape. |
| 55 | A union that merges nothing and a difference that removes nothing are errors | Silently doing nothing (or eating the tool body) is worse than a reason. |
| 56 | Fuzzy values are offered, never applied by themselves | Fuzziness changes geometry, so it is the user's choice. The suggestion is tested before it is shown. |
| 57 | Seam clean-up protects edges that already split one surface | Otherwise the next boolean or extrude erases imprints. |
| 58 | Region / surface profiles: overlap cuts, resting contact adds, else new body | Direction-based add/cut without asking; Mode (B) overrides. |
| 59 | Push/pull uses kernel face offset, falling back to prisms for flat faces; imprinted faces use prisms directly | Offset keeps neighbours (drafted sides, hole radius); coplanar neighbours cannot be extended. |
| 60 | Offsets that take a cylinder or sphere radius through zero are refused | OCCT builds the mirrored surface and it passes validation. |
| 61 | Extrude up to a body splits a long prism and keeps the part on the face | Works for flat, slanted, curved and solid targets; `BRepFeat` "until" forms are fragile. |
| 62 | Positive draft widens, measured from the source face, also for both sides | Predictable for new bodies and cuts. |
| 63 | Preview bodies are draft meshes without a B-rep, removed before any computation | A preview that looks like a body gets booleaned with itself. |
| 64 | Placed primitives keep canonical axis-aligned B-reps; orientation is the object's rotation | Exact, and redo only needs `origin`, `rotation` and sizes. |
| 65 | Imprint places section edges on faces by geometry and splits crossings first | `HasAncestorFaceOn1` returns nothing on coplanar faces. |
