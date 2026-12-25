# Feature checklist

Status: **done** (CI-proven and complete) / **partial** / **todo**.
IDs are permanent. Never renumber them.

"Verified" keys:
- **CI-U** unit tests, **CI-B** headless Blender tests: GitHub Actions, windows-latest, Blender 5.3.1.
- **GUI-L** clicked through by an agent in windowed Blender 5.3.1 on **Linux** with software GL.
  Nobody has yet used the UI on Windows with a real GPU.
- **SIM-L** `scripts/test_gui_linux.sh`: simulated mouse and keyboard input in that same
  Linux window. Repeatable, but not part of CI.

## Phase 5: solid creation and booleans
Status per tool is in the Tools table below (PRM-*, SLD-*, BOL-*). **CI-B** here is
`tests/blender/solids.py`; **SIM-L** is `tests/gui/solids.py` (Linux, not in CI).

| Item | Status | Verified |
|---|---|---|
| Primitives: click placement with snapping, typed sizes, on a face or the construction plane | done; cone top radius only in the redo panel | CI-U (steps), CI-B (properties), SIM-L (box, cylinder, on a face) |
| Extrude: distance, symmetric (each side), two sides, draft angle, up to a body | done | CI-U, CI-B, SIM-L |
| Extrude / Push-Pull of regions adds, cuts or makes a new body by direction | done | CI-U, CI-B, SIM-L (cut) |
| Boolean failure reasons, fuzzy-value retry, keep tools | done | CI-U, CI-B, SIM-L (F retry) |
| Analytic volume, coplanar, touching, multiple-body tests | done | CI-U |

## Phase 4: sketching and curves
Status and proof per tool are in the Tools table below (PLN-*, SKT-*, CRV-*).
SIM-L here is `tests/gui/sketching.py` (Linux, not in CI).

| Item | Status | Verified |
|---|---|---|
| Live dimensions, typed and locked while drawing | done | CI-U, SIM-L (width/height; others unit-tested) |
| Closed-region detection with holes, selectable faces | done | CI-U, CI-B, SIM-L |
| Extrude a region face into a new solid (part of SLD-001) | done | CI-U, CI-B, SIM-L |

## Phase 3: selection, snapping, gizmos, transforms
| ID | Item | Status | Verified |
|---|---|---|---|
| SEL-001 | Click and Shift+click: vertex, edge (screen tolerance), face, body (BVH) | done | CI-U, CI-B, SIM-L |
| SEL-002 | Select-through (Alt+Z) | done | CI-B, SIM-L |
| SEL-003 / 004 | Select all (A) / deselect (Alt+A) | done | SIM-L (not in CI) |
| SEL-005 | Hover pre-highlight | done | SIM-L |
| SEL-006 | Box (drag) and lasso (Ctrl+drag); right to left = crossing | done for BDM bodies (other objects: click or A only) | CI-U, CI-B (box), SIM-L |
| SEL-007 | Double-click: tangent edge chain, else face loop; smooth face region | done | CI-U, CI-B (loop), SIM-L (loop) |
| SNP-001 | Snap switch (Shift+Tab, Ctrl inverts), per-kind toggles (Alt+1..7, panel) | done | CI-U, SIM-L (switch only; Ctrl, Alt+1..7 and kind buttons not simulated) |
| SNP-002 | Endpoint, midpoint, center, intersection, on-edge, on-face, grid, with indicator | done; intersections are true 3D crossings only | CI-U, CI-B, SIM-L (intersection: not simulated) |
| GIZ-001 | Gizmo framework: axis, plane, ring, arrow | done | CI-U, SIM-L |
| GIZ-002 | Shift precision, axis locks, typed expressions with units | done | CI-U, SIM-L |
| FRM-001 | Tool state machine base class, docs/ADDING_TOOLS.md | done | CI-U, SIM-L |
| XFM-004 | Pivot: median, active, cursor, origin, individual, picked point | done | CI-B (except active, cursor), SIM-L (picked) |
| ORG-001 | Duplicate (Shift+D), bodies and curves | done | CI-B, SIM-L |
| ORG-002 | Align bounding boxes (Alt+L) | done; no face-to-face alignment | CI-B, SIM-L |
| XFM-005 | Move / rotate / scale of sketch curves (wire bodies) | done | CI-B |

## Phase 2 interface
| ID | Item | Status | Verified |
|---|---|---|---|
| UI-002 | Enter / Exit with exact restore (also disable, load, save, maximize) | done | CI-B, GUI-L |
| UI-003 | Viewport toolbar, flyouts, mode bar, tool panel, status bar | done; wheel scrolling and tooltips covered by layout tests only | CI-U, GUI-L |
| UI-004 | Mode hotkeys (no keyconfig is edited), Shift+A menu | done | CI-U, CI-B, GUI-L |
| UI-005 | Original vector icons (`scripts/make_icons.py`) | done | CI-U, GUI-L |
| UI-006 | Autosave while the mode runs | partial: one forced write observed on Linux | GUI-L |

## Phases
The task brief's Phase 1 (geometry core, mesh bridge, persistence) is complete. The phase
numbers in the tables below are the older roadmap and only give a suggested order:
0 foundation · 1 selection, transform, UI framework · 2 planes and sketching ·
3 solids · 4 booleans · 5 solid editing · 6 sweeps and surfaces ·
7 patterns, organisation, measurement · 8 view, materials, interchange

## Foundation
| ID | Item | Status | Verified |
|---|---|---|---|
| FND-001 | Extension skeleton, tool registry, generated panel | done | CI-B, GUI-L |
| FND-002 | B-rep persistence, mesh id mapping, save/load, undo/redo | done | CI-U, CI-B |
| FND-003 | CI on windows-latest with Blender 5.3 | done | CI |
| FND-004 | Release workflow | partial | **untested** (never run) |
| FND-005 | Rebuild Mesh, quality setting (Draft/Normal/Fine) | done | CI-U, CI-B |
| FND-006 | Apply Scale (bake scale into the B-rep) | done | CI-U, CI-B |
| FND-007 | Blender's Object > Apply is followed by the B-rep | done for solids | CI-U, CI-B, GUI-L |
| FND-008 | Core document model: bodies, construction planes, results, typed errors | done: planes have tools and are saved in the .blend | CI-U |
| FND-009 | History-based sub-shape naming | partial: no tool uses it yet | CI-U |
| FND-010 | Duplicate / append gives an independent body | done | CI-B, GUI-L (Shift+D) |
| FND-011 | Third-party license texts in the package | partial: current upstream texts, not matched to bundled builds | CI-U (files exist) |

## Tools
| ID | Tool | Phase | Status | Verified |
|---|---|---|---|---|
| PLN-001 | Construction plane: world XY | 2 | done | CI-U, CI-B |
| PLN-002 | Construction plane: world XZ | 2 | done | CI-U, CI-B |
| PLN-003 | Construction plane: world YZ | 2 | done | CI-U (maths); tool not clicked |
| PLN-004 | Construction plane: from a flat face | 2 | done | CI-B (selection injected); not clicked |
| PLN-005 | Construction plane: 3 points | 2 | done | CI-U, CI-B, SIM-L |
| PLN-006 | Look at the plane (Shift+V) | 2 | partial: result not asserted | SIM-L (key pressed only) |
| PLN-007 | Plane grid on/off (Shift+G); grid snap follows the plane | 2 | partial: snapping on non-XY planes not asserted | CI-B, SIM-L (switch) |
| SKT-001 | Line | 2 | done | CI-U, CI-B, SIM-L |
| SKT-002 | Polyline | 2 | done | CI-U, CI-B, SIM-L |
| SKT-003 | Rectangle, corner | 2 | done | CI-U, CI-B, SIM-L |
| SKT-004 | Rectangle, center | 2 | done | CI-U, CI-B, SIM-L |
| SKT-005 | Rectangle, 3-point | 2 | done | CI-U, CI-B, SIM-L |
| SKT-006 | Circle, center | 2 | done | CI-U, CI-B, SIM-L |
| SKT-007 | Circle, 2-point | 2 | done | CI-U, CI-B, SIM-L |
| SKT-008 | Circle, 3-point | 2 | done | CI-U, CI-B, SIM-L |
| SKT-009 | Arc, center | 2 | done | CI-U, CI-B, SIM-L |
| SKT-009B | Arc, 3-point | 2 | done | CI-U, CI-B, SIM-L |
| SKT-009C | Arc, tangent | 2 | done | CI-U, CI-B, SIM-L |
| SKT-010 | Ellipse | 2 | done | CI-U, CI-B, SIM-L |
| SKT-011 | Polygon (inside/around circle) | 2 | done; the around-circle button not clicked | CI-U, CI-B, SIM-L |
| SKT-012 | Slot | 2 | done | CI-U, CI-B, SIM-L |
| SKT-013 | Spline, through points | 2 | done | CI-U, CI-B, SIM-L |
| SKT-014 | Spline, control points | 2 | done | CI-U, CI-B, SIM-L |
| CRV-001 | Trim | 2 | done | CI-U, CI-B, SIM-L |
| CRV-002 | Extend (lines, arcs, elliptic arcs) | 2 | done | CI-U, CI-B, SIM-L |
| CRV-003 | Offset curve | 2 | done; round-corner option not tested | CI-U, CI-B, SIM-L |
| CRV-004 | Curve fillet (lines and arcs) | 2 | done | CI-U, CI-B, SIM-L |
| CRV-005 | Curve chamfer | 2 | done | CI-U, CI-B, SIM-L |
| CRV-006 | Join | 2 | done | CI-U, CI-B, SIM-L |
| CRV-007 | Explode | 2 | done | CI-U, CI-B, SIM-L |
| CRV-008 | Construction geometry toggle | 2 | done; dashed drawing not inspected | CI-B |
| CRV-009 | Spline point editing | 2 | partial: move points only (no add/delete) | CI-U, CI-B, SIM-L |
| XFM-001 | Move | 1 | done for bodies and curves (not faces/edges) | CI-B, SIM-L |
| XFM-002 | Rotate | 1 | done for bodies and curves; no point snapping (Ctrl: angle steps) | CI-B, SIM-L |
| XFM-003 | Scale | 1 | done for bodies and curves; axis scale uses body axes; no point snapping | CI-B, SIM-L |
| UI-001 | Command search | 1 | done | CI-B, GUI-L |
| PRM-001 | Box (two corners, height) | 3 | done | CI-U, CI-B, SIM-L |
| PRM-002 | Cylinder | 3 | done | CI-U, CI-B, SIM-L |
| PRM-003 | Sphere | 3 | done; interactive placement not simulated | CI-U, CI-B |
| PRM-004 | Cone | 3 | partial: top radius only via redo panel; placement not simulated | CI-U, CI-B |
| PRM-005 | Torus | 3 | done; interactive placement not simulated | CI-U, CI-B |
| SLD-001 | Extrude (symmetric, two sides, draft, up to body) | 3 | done | CI-U, CI-B, SIM-L |
| SLD-002 | Push/pull faces and regions | 3 | done; complex neighbourhoods may be refused | CI-U, CI-B, SIM-L |
| SLD-003 | Revolve (plane axes, edge, line, two points; any angle) | 3 | done; two-point picking not simulated | CI-U, CI-B, SIM-L |
| BOL-001 | Union | 4 | done | CI-U, CI-B, SIM-L |
| BOL-002 | Difference | 4 | done | CI-U, CI-B, GUI-L (Phase 2) |
| BOL-003 | Intersect | 4 | done | CI-U, CI-B |
| BOL-004 | Slice | 4 | done | CI-U, CI-B, SIM-L |
| BOL-005 | Cut with curves or the construction plane | 4 | done | CI-U, CI-B, SIM-L (plane) |
| BOL-006 | Imprint curves or a body | 4 | done | CI-U, CI-B, SIM-L (body) |
| MOD-001 | Fillet, constant | 5 | done (constant radius) | CI-U, CI-B, GUI-L |
| MOD-002 | Fillet, variable | 5 | todo | - |
| MOD-003 | Chamfer | 5 | done (equal distance) | CI-U, CI-B (not clicked) |
| MOD-004 | Offset face | 5 | done (faces or whole body; complex shapes may be refused) | CI-U, CI-B, GUI-L |
| MOD-005 | Move face | 5 | todo | - |
| MOD-006 | Shell | 5 | todo | - |
| MOD-007 | Thicken | 5 | todo | - |
| MOD-008 | Delete face with healing | 5 | done (X key; also deletes bodies) | CI-U, CI-B; GUI-L body delete only |
| MOD-009 | Draft | 5 | todo | - |
| SRF-001 | Sweep | 6 | todo | - |
| SRF-002 | Pipe | 6 | todo | - |
| SRF-003 | Loft | 6 | todo | - |
| SRF-004 | Patch | 6 | todo | - |
| SRF-005 | Bridge | 6 | todo | - |
| PAT-001 | Mirror | 7 | todo | - |
| PAT-002 | Linear array | 7 | todo | - |
| PAT-003 | Radial array | 7 | todo | - |
| PAT-004 | Curve array | 7 | todo | - |
| ORG-003 | Groups / outliner | 7 | todo | - |
| ORG-004 | Isolate | 7 | todo | - |
| ORG-005 | Hide | 7 | todo | - |
| MSR-001 | Measure | 7 | todo | - |
| MSR-002 | Dimensions | 7 | todo | - |
| VIS-001 | Section view | 8 | todo | - |
| VIS-002 | Materials | 8 | todo | - |
| IO-001 | STEP import | 8 | todo | - |
| IO-002 | STEP export | 8 | todo | - |
| IO-003 | IGES import | 8 | todo | - |
| IO-004 | IGES export | 8 | todo | - |
| IO-005 | Mesh export | 8 | todo | - |
| IO-006 | Mesh to solid | 8 | todo | - |
