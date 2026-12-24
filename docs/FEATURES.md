# Feature checklist

Status: **done** (CI-proven and complete) / **partial** / **todo**.
IDs are permanent. Never renumber them.

"Verified" keys:
- **CI-U** unit tests, **CI-B** headless Blender tests: GitHub Actions, windows-latest, Blender 5.3.1.
- **GUI-L** clicked through by an agent in windowed Blender 5.3.1 on **Linux** with software GL.
  Nobody has yet used the UI on Windows with a real GPU.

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
| FND-008 | Core document model: bodies, construction planes, results, typed errors | partial: planes have no UI and are not saved | CI-U |
| FND-009 | History-based sub-shape naming | partial: no tool uses it yet | CI-U |
| FND-010 | Duplicate / append gives an independent body | done | CI-B, GUI-L (Shift+D) |
| FND-011 | Third-party license texts in the package | partial: current upstream texts, not matched to bundled builds | CI-U (files exist) |

## Tools
| ID | Tool | Phase | Status | Verified |
|---|---|---|---|---|
| SEL-001 | Selection modes (vertex, edge, face, solid) | 1 | done (click and Shift+click; no box select or hover highlight) | CI-U, CI-B, GUI-L |
| XFM-001 | Move | 1 | done for bodies (not faces/edges) | CI-B, GUI-L |
| XFM-002 | Rotate | 1 | done for bodies | CI-B, GUI-L |
| XFM-003 | Scale | 1 | done for bodies; axis scale uses body axes | CI-B, GUI-L |
| UI-001 | Command search | 1 | done | CI-B, GUI-L |
| PLN-001 | Construction planes | 2 | todo (core data type only) | - |
| SKT-001 | Line | 2 | todo | - |
| SKT-002 | Polyline | 2 | todo | - |
| SKT-003 | Rectangle, corner | 2 | todo | - |
| SKT-004 | Rectangle, center | 2 | todo | - |
| SKT-005 | Rectangle, 3-point | 2 | todo | - |
| SKT-006 | Circle, center | 2 | todo | - |
| SKT-007 | Circle, 2-point | 2 | todo | - |
| SKT-008 | Circle, 3-point | 2 | todo | - |
| SKT-009 | Arc | 2 | todo | - |
| SKT-010 | Ellipse | 2 | todo | - |
| SKT-011 | Polygon | 2 | todo | - |
| SKT-012 | Slot | 2 | todo | - |
| SKT-013 | Spline, through points | 2 | todo | - |
| SKT-014 | Spline, control points | 2 | todo | - |
| CRV-001 | Trim | 2 | todo | - |
| CRV-002 | Extend | 2 | todo | - |
| CRV-003 | Offset curve | 2 | todo | - |
| CRV-004 | Curve fillet | 2 | todo | - |
| CRV-005 | Curve chamfer | 2 | todo | - |
| CRV-006 | Join | 2 | todo | - |
| CRV-007 | Explode | 2 | todo | - |
| PRM-001 | Box | 3 (temporary version done) | done | CI-U, CI-B, GUI-L |
| PRM-002 | Cylinder | 3 (temporary version done) | done | CI-U, CI-B, GUI-L |
| PRM-003 | Sphere | 3 (temporary version done) | done | CI-U, CI-B (interactive drag not clicked) |
| PRM-004 | Cone | 3 (temporary version done) | done | CI-U, CI-B (interactive drag not clicked) |
| PRM-005 | Torus | 3 (temporary version done) | done | CI-U, CI-B (interactive drag not clicked) |
| SLD-001 | Extrude | 3 | partial: flat faces of solids only (no sketch profiles) | CI-U, CI-B, GUI-L |
| SLD-002 | Push/pull | 3 | todo | - |
| SLD-003 | Revolve | 3 | todo | - |
| BOL-001 | Union | 4 | done | CI-U, CI-B; GUI-L preview only |
| BOL-002 | Difference | 4 | done | CI-U, CI-B, GUI-L |
| BOL-003 | Intersect | 4 | done | CI-U, CI-B |
| BOL-004 | Slice | 4 | todo | - |
| BOL-005 | Cut | 4 | todo | - |
| BOL-006 | Imprint | 4 | todo | - |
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
| ORG-001 | Duplicate | 7 | todo | - |
| ORG-002 | Align | 7 | todo | - |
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
