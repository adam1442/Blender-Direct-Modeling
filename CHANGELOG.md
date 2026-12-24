# Changelog

## [Unreleased] - 0.0.1
### Added (Phase 1, not yet verified by CI)
- Immutable document model, construction planes and typed errors.
- Binary B-rep storage with schema version and checksum (old data still loads).
- History-based reference remapping; transform rule and Apply Scale.
- Exact corner normals, edge polylines, wire support, quality settings, mesh cache.
- Cylinder, sphere, cone, torus; Rebuild Mesh.
- Load, undo, redo and duplicate handlers.
- Unit tests and a headless persistence test.

### Added (Phase 0)
- Extension skeleton for Blender 5.3 Windows x64 with bundled OCP 8.0.1.1.0.
- Geometry core: box, constant fillet, validity, volume, serialization, id-mapped tessellation.
- Box tool, tool registry, generated toolbar and keymap.
- Unit tests, headless Blender smoke test, CI and Release workflows.
