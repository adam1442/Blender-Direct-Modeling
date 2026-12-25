# Changelog

## Unreleased: Phase 5
### Added
- Primitives placed by clicking, with snapping, typed sizes and face alignment.
- Extrude: symmetric, two sides, draft angle, up to a body; add/cut/new.
- Push/Pull for faces and sketch regions; Revolve; Slice; Cut; Imprint.
- Boolean failure reasons and fuzzy-value retry.
### Fixed
- Offsetting past a cylinder or sphere radius produced a mirrored body.
- A sketch region drawn on a face could not be clicked.
- Redrawing an identical sketch after deleting it gave no region face.
- Long problem messages were cut off in the tool panel.

## Unreleased: Phase 4
### Added
- Construction planes (world, face, 3-point), plane grid and view alignment.
- Line, polyline, rectangles, circles, arcs, ellipse, polygon, slot and splines with
  live, editable dimensions; spline point editing.
- Trim, extend, offset, curve fillet and chamfer, join, explode, construction geometry.
- Automatic region faces with holes; extrude a region into a solid.
### Fixed
- Curves are drawn in a light colour in the mode.

## 0.1.0 (unreleased)
### Added (Phase 3)
- Hover highlight, box and lasso selection, select-through, double-click chains and loops.
- Snapping (endpoint, midpoint, center, intersection, edge, face, grid) with indicator.
- Gizmos for Move, Rotate, Scale; arrow on Extrude and Offset; Shift precision.
- Typed expressions with units. Pivot choices. Duplicate (Shift+D) and Align (Alt+L).
- Tool state machine; docs/ADDING_TOOLS.md.

### Changed
- In Direct Modeling, G / R / S show a gizmo first; press the key again to follow the mouse.

### Fixed
- Hidden elements could be picked in orthographic views (found while testing).

### Added
- Direct Modeling mode with full restore, viewport interface and original icons.
- Selection modes (vertex, edge, face, body); keys 1-4, G/R/S, E, B, O, Q, X, F, Shift+A.
- Modal tools with live preview and typed values: primitives, Extrude, Boolean,
  Fillet/Chamfer, Offset, Delete (with face healing), Move, Rotate, Scale.
- Autosave fallback while the mode is running.

## [Unreleased] - 0.0.1
### Added (Phase 1, verified by Windows CI)
- Immutable document model, construction planes and typed errors.
- Binary B-rep storage with schema version and checksum (old data still loads).
- History-based reference remapping; transform rule and Apply Scale.
- Exact corner normals, edge polylines, wire support, quality settings, mesh cache.
- Cylinder, sphere, cone, torus; Rebuild Mesh.
- Load, undo, redo and duplicate handlers.
- Unit tests, headless persistence and native-tool tests, local Linux test script.
- Blender's Apply Transforms is followed by the B-rep.
- Third-party license texts in the package.

### Fixed
- Wrong volume on non-uniformly scaled curved bodies.
- Possible id collision between duplicated bodies.

### Added (Phase 0)
- Extension skeleton for Blender 5.3 Windows x64 with bundled OCP 8.0.1.1.0.
- Geometry core: box, constant fillet, validity, volume, serialization, id-mapped tessellation.
- Box tool, tool registry, generated toolbar and keymap.
- Unit tests, headless Blender smoke test, CI and Release workflows.
