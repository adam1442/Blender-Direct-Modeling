# Handoff after Phase 4 (sketching and curves)

## Done
All Phase 4 task items. Status and proof per tool: FEATURES.md. Code map:
- `core/sketch.py` curve builders, `core/curves.py` editing, `core/regions.py` faces,
  `core/planes.py` plane maths; `interaction/sketch_state.py` live dimensions.
- `bridge/sketch.py` curve objects, planes on the scene, derived region objects.
- `tools/sketch_tools.py`, `tools/curve_tools.py`, `tools/plane_tools.py`.

## How it was checked
- `tests/unit` (216, Linux locally and Windows CI), `tests/blender/sketching.py` (in CI).
- `tests/gui/sketching.py` and `interaction.py`: Linux only, not in CI. Run with
  `BDM_GUI_TEST=tests/gui/sketching.py scripts/test_gui_linux.sh <blender>`.
  Run both after any change in `interaction/`, `ui/` or a tool.
- **Never run on Windows with a real GPU.**

## Known limits
- The tool panel is tall while drawing and covers part of the view; clicks on it place no point.
- Deleting or hiding curves with Blender's own commands (outliner) leaves region faces
  stale until the next BDM operation.
- A deleted region object stays deleted until the curves change.
- Region detection runs on every confirmed operation over all visible curves; speed with
  many curves is unmeasured. Extruded solids are not linked to their sketch.
- Curve tools act on whole bodies; single curve segments cannot be moved.
- Spline editing only moves points. Curve fillet needs lines or arcs.
- Offsetting closed curves inwards is refused beyond half the narrowest width (a guard:
  OpenCASCADE segfaulted on a circle offset larger than its radius). Near that limit,
  narrow concave shapes can give odd results. Other OCCT offset crashes are not ruled out.
- Not clicked in any test: panel option buttons of sketch/offset/corner tools, `X`
  construction while drawing, From Face button, World XZ/YZ buttons.
- Older limits still apply: material indices lost on rebuild; Release workflow never run.

## Next steps, in order
1. User runs MANUAL_TEST.md (Phase 4) on Windows; fix what it shows.
2. Make the drawing panel compact (dimensions are already shown at the cursor).
3. Depsgraph-based region refresh for native delete/hide.
4. Push/pull, move face, revolve from profiles (`ops.extrude_profile` is the start).
5. Carry selection through operations with `core/naming.py`; STEP import/export.
