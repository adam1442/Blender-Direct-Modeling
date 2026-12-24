# Handoff after Phase 1 (geometry core, mesh bridge, persistence)

## Done and proven by Windows CI (Blender 5.3.1, Python 3.13)
- `core/`: document model, typed errors, binary B-rep (`bdm2`, checksum, reads `bdm1`),
  ids, history naming, five primitives, transform rule, affine fit, tessellation.
- `bridge/`: exact corner normals, id attributes, LRU mesh cache, load/undo/redo/depsgraph
  handlers, duplicate and append independence, Blender Apply Transforms followed.
- Temporary N-panel (tab **BDM**): 5 primitives, Rebuild Mesh, Apply Scale, Mesh Quality.

## History note
The first Phase 1 attempt (`eafae26`) was reverted after 2 failing unit tests. It was
restored and fixed. Cause: `BRepGProp.VolumeProperties` without `Eps` is about 1 % off on
the rational B-splines made by non-uniform scaling. The geometry itself was right.

## Not tested
- UI on Windows with a real GPU (see MANUAL_TEST.md).
- Release workflow. No release exists yet.
- Performance with many or very complex bodies.
- Library-linked (not appended) bodies: the handlers skip them on purpose.

## Known limits
- Primitives have no modal preview, Enter/RMB/Esc handling or custom icons.
- Rebuilding a mesh drops per-face material indices and custom attributes (fix before VIS-002).
- **Phase 2 must handle this:** Apply Transforms cannot be followed for flat meshes
  (sheets, sketches, wires) because the affine fit is not unique; they are only flagged.
- A free edit in Edit Mode leaves the B-rep unchanged and shows a panel warning.
  An exactly affine edit of all vertices counts as a transform and is applied to the B-rep.
- Alt+D (linked duplicate) becomes an independent body with its own mesh.
- `ConstructionPlane` objects are not yet stored in the .blend.

## Next steps, in order
1. Selection modes (SEL-001) from `bdm_face_id` / `bdm_edge_id` / `bdm_vertex_id`;
   carry selections with `core/naming.py`.
2. A modal tool base in `interaction/` (preview with quality `DRAFT`, numeric input,
   Enter/RMB confirm, Esc cancel, one undo step), then move the primitives onto it.
3. Custom toolbar, icons, command search, all generated from `tools/registry.py`.
4. Run Actions → Release once as a draft and inspect the zip.

## Local testing (much faster than waiting for CI)
`PYTHONPATH=<dir with cadquery-ocp-novtk>` then `python -m pytest tests/unit`.
For Blender: download the Linux 5.3 tarball, `apt-get install libgl1 libegl1 libxrender1
libxi6 libxkbcommon0 libsm6 libxfixes3 libxxf86vm1`, then
`scripts/test_local_linux.sh /path/to/blender`. A windowed session also works under Xvfb
with `--gpu-backend opengl`, `LIBGL_ALWAYS_SOFTWARE=1` and `xdotool`.
