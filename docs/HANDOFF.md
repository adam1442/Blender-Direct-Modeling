# Handoff after Phase 5 (solid creation and booleans)

## Done
Every Phase 5 task item. Status and proof per tool: FEATURES.md. Code map:
- `core/booleans.py` (reasons, fuzzy), `core/solids.py` (extrude, push/pull, revolve, slice,
  cut, imprint), `core/unify.py` (seam clean-up that keeps imprints).
- `tools/common.py` `ChangeTool` (update / add / consume bodies in one undo step),
  `tools/extrude.py`, `tools/revolve.py`, `tools/split.py`, `tools/boolean.py`.
- `interaction/place_state.py` + `tools/add_box.py` `PrimitiveTool` (click placement).

## How it was checked
- `tests/unit` and `tests/blender/*.py`: Linux locally and Windows CI.
- `tests/gui/{interaction,sketching,solids}.py`: **Linux only, not in CI** (Xvfb, software GL,
  event simulation). Run all three after any change in `interaction/`, `ui/` or a tool:
  `BDM_GUI_TEST=tests/gui/solids.py scripts/test_gui_linux.sh <blender>`. They caught bugs
  headless tests cannot (previews merging with themselves, unclickable regions).
  Screenshots there can lag one frame; `area.tag_redraw()` and wait before judging one.
- **Never run on Windows with a real GPU.**

## Open issue found in the CI log (predates Phase 5, not fixed)
On Windows only, `tests/blender/phase3.py` logs `ImportError: DLL load failed while importing
OCP` from `register()`: it calls `wm.read_factory_settings` and re-enables the add-on in the
same session. The job stays green because Blender only prints the error. The same line is in
the Phase 4 run (51677481873). Install, smoke test, normal startups and disable/re-enable
(`mode.py`) log no error. Cause not confirmed (suspected: wheel DLL directory after the
reset). Next: reproduce in CI, and make the Blender tests fail on "Exception in module
register()".

## Known limits
- Extrude to body: one target body; it must cover the whole face.
- Draft needs flat, cylindrical or conical side faces.
- Push/pull: radius-through-zero is guarded for cylinders and spheres only; cones and tori
  rely on the volume and validity checks.
- Revolve: the axis must lie in the plane of a face profile. Curves give surfaces, which
  booleans and push/pull do not accept.
- Cut and Imprint project curves right through the body (front and back). A curve that misses
  is silently ignored when other curves do cut.
- Imprints survive later booleans only on planes, cylinders and spheres.
- A boolean that leaves several lumps stays one object (Slice and Cut make separate ones).
- Split pieces copy material slots; per-face material indices are lost (older limit).
- Cone top radius cannot be set while placing (redo panel).
- Not simulated: toolbar clicks on the new buttons, extrude B key, revolve two-point pick,
  plane-offset arrow drag, sphere/cone/torus placement, F9 redo panel.
- Preview speed on complex bodies is unmeasured. A failing boolean tries up to four fuzzy
  values to suggest one, which multiplies its cost.
- Older limits from Phase 4 still apply (tall drawing panel, stale regions after native
  delete or hide until the next BDM edit). The Release workflow has never run.

## Next steps, in order
1. User runs MANUAL_TEST.md (Phase 5) on Windows; fix what it shows.
2. Phase 6 solid editing: move face, shell, draft on existing faces (reuse
   `solids._segment` / `BRepOffsetAPI_DraftAngle`), variable fillet.
3. Carry selection through operations with `core/naming.py` (it is cleared today).
4. Cone top radius stage; per-face materials; STEP import/export.
