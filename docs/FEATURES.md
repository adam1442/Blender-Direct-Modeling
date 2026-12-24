# Feature checklist

Status: **done** (CI-proven and complete) / **partial** / **todo**.
"Verified" says how. The Phase 0 commit has a successful CI run; Phase 1 code has
**not been run**. IDs are permanent. Never renumber them.

## Phases (original roadmap; see DECISIONS 18)
0 foundation · 1 selection, transform, UI framework · 2 planes and sketching ·
3 solids · 4 booleans · 5 solid editing · 6 sweeps and surfaces ·
7 patterns, organisation, measurement · 8 view, materials, interchange

## Foundation
| ID | Item | Status | Verified |
|---|---|---|---|
| FND-001 | Extension skeleton and tool registry | partial | Phase 0 CI |
| FND-002 | B-rep persistence, mesh id mapping, handlers, duplicates | partial | save/load: Phase 0 CI; rest untested |
| FND-003 | CI on windows-latest with Blender 5.3 | partial | Phase 0 CI |
| FND-004 | Release workflow | partial | untested |
| FND-005 | Rebuild Mesh and quality setting | partial | untested |
| FND-006 | Apply Scale | partial | untested |
| FND-007 | Document model, typed errors, binary serialization | partial | untested |
| FND-008 | History-based naming | partial (fillet only) | untested |

## Tools
| ID | Tool | Phase | Status | Verified |
|---|---|---|---|---|
| SEL-001 | Selection modes (vertex, edge, face, solid) | 1 | todo | - |
| XFM-001 | Move | 1 | todo | - |
| XFM-002 | Rotate | 1 | todo | - |
| XFM-003 | Scale | 1 | todo | - |
| UI-001 | Command search | 1 | todo | - |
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
| PRM-001 | Box | 3 | partial: redo-panel input, no modal preview or custom icon | Phase 0 CI (operator runs) |
| PRM-002 | Cylinder | 3 | partial: as PRM-001 | untested |
| PRM-003 | Sphere | 3 | partial: as PRM-001 | untested |
| PRM-004 | Cone | 3 | partial: as PRM-001 | untested |
| PRM-005 | Torus | 3 | partial: as PRM-001 | untested |
| SLD-001 | Extrude | 3 | todo | - |
| SLD-002 | Push/pull | 3 | todo | - |
| SLD-003 | Revolve | 3 | todo | - |
| BOL-001 | Union | 4 | todo | - |
| BOL-002 | Difference | 4 | todo | - |
| BOL-003 | Intersect | 4 | todo | - |
| BOL-004 | Slice | 4 | todo | - |
| BOL-005 | Cut | 4 | todo | - |
| BOL-006 | Imprint | 4 | todo | - |
| MOD-001 | Fillet, constant | 5 | partial: kernel function only, no UI | Phase 0 CI (kernel) |
| MOD-002 | Fillet, variable | 5 | todo | - |
| MOD-003 | Chamfer | 5 | todo | - |
| MOD-004 | Offset face | 5 | todo | - |
| MOD-005 | Move face | 5 | todo | - |
| MOD-006 | Shell | 5 | todo | - |
| MOD-007 | Thicken | 5 | todo | - |
| MOD-008 | Delete face with healing | 5 | todo | - |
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
