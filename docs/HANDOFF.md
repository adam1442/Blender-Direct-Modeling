# Handoff after Phase 3 (selection, snapping, gizmos, transforms)

## Done
All Phase 3 task items; status and proof per item in FEATURES.md. To write a new tool
read ADDING_TOOLS.md.

## How it was checked
- Windows CI (Blender 5.3.1): unit tests, and headless tests including
  `tests/blender/phase3.py` (curve transforms, pivots, duplicate, align, picking and
  snapping functions against a hand-built orthographic view).
- Linux only, not in CI: `scripts/test_gui_linux.sh` drives the real modal router, tools
  and drawing with simulated events. **Run it after any change in `interaction/`, `ui/`
  or a tool.** It found four bugs that the headless tests could not.
- **Never run on Windows with a real GPU.**

## Known limits
- No tool creates sketch curves; curve support was tested with curves made from script
  (`core.primitives.make_polyline` / `make_circle`).
- G/R/S move whole bodies, also in vertex/edge/face mode (the panel says so).
- Box and lasso take BDM bodies only. Snapping ignores non-BDM meshes.
- Rotate and Scale do not snap to points (Ctrl gives 5 degree / 0.1 steps).
- One typed value at a time (no X, Y, Z triple).
- Picking/snapping performance on large models is unmeasured. Box selection with
  occlusion casts up to 6 Python rays per element; intersection search is O(edges^2),
  capped at 4000 close pairs.
- Sub-selection is still cleared after a geometry operation (`core/naming.py` unused).
- Snap settings reset when the mode is re-entered.
- Extrude/Offset arrow only shows direction; it is not dragged.
- A click beside every handle, before changing anything, ends a transform with
  "nothing to move".
- After typing a number, `c` means centimetres (press C for chamfer before typing).
- Rebuilding a mesh still drops material indices (fix before VIS-002).
- Release workflow never run.

## Next steps, in order
1. Have the user run MANUAL_TEST.md on Windows; fix what it shows.
2. Construction planes (stored in the .blend) and sketch tools (SKT-*) on `ModalTool`,
   using `self.snap(context)`; feed the plane to the grid snap (`snapping.grid_point`).
3. Extrude sketch profiles; push/pull and move face with `FaceDistanceTool`.
4. Carry selection through operations with `core/naming.py`.
5. STEP import/export (IO group).

## GUI testing without root
`apt-get -o Dir::State::Lists=/tmp/apt/lists -o Dir::Cache=/tmp/apt/cache update`, then
`install -d` with the same options for `xvfb libgl1 libegl1 libgl1-mesa-dri libglx-mesa0
libegl-mesa0 libxrender1 libxi6 libxkbcommon0 libxkbcommon-x11-0 libsm6 libxfixes3
libxxf86vm1 xkb-data x11-xkb-utils imagemagick`; unpack with `dpkg -x` into a prefix and set
`LD_LIBRARY_PATH` and `LIBGL_DRIVERS_PATH`. Xvfb looks for `xkbcomp` in `/usr/bin`: patch
that string in a copy of the binary to a 8-character path such as `/tmp/xkb`, and pass
`-xkbdir`. Start with `+extension GLX`, export `LIBGL_ALWAYS_SOFTWARE=1`.
`RegionView3D.update()` segfaults in background Blender.
