# Handoff after Phase 2 (mode, interface, keymap)

## Done
Direct Modeling mode, viewport UI, icons, registry-driven keys/search/add menu/panel,
selection modes, and modal tools: 5 primitives, Extrude, Boolean, Fillet/Chamfer, Offset,
Delete, Move/Rotate/Scale. Status and proof per item: FEATURES.md.

## How it was checked
- Windows CI (Blender 5.3): unit tests and headless Blender tests. These call the operators'
  `execute`; **they cannot drive modal input or drawing**.
- Modal input and drawing: clicked through by an agent in Blender 5.3.1 on Linux under Xvfb
  (software GL) with xdotool. Never on Windows with a real GPU.

## Bugs found only by the GUI run (all fixed)
1. A method named `options` was shadowed by `Operator.options`: every modal tool crashed.
2. Disabling the add-on mid-tool left the preview in place.
3. Exit while maximized did not restore the viewport (areas swap their data).
Lesson: run a GUI pass after touching `interaction/`.

## Known limits
- G/R/S move whole bodies, also in vertex/edge/face mode (the panel says so).
- No box select, hover pre-highlight, snapping or gizmo handles.
- Selection is cleared after a geometry operation (`core/naming.py` is not used yet).
- Selected edges and vertices are drawn through the model.
- While a tool runs, numpad digits type values instead of changing the view.
- Keys act only with the mouse over a 3D View's main region. Object Mode only; Tab is blocked.
- The mode lives in one window. Sketch, Surface and IO groups are hidden (no tools yet).
- Previews run on the main thread; performance on complex bodies is unmeasured.
- Rebuilding a mesh still drops material indices (fix before VIS-002).
- Release workflow never run.

## Next steps, in order
1. Have the user run MANUAL_TEST.md on Windows; fix what it shows.
2. Carry selection through operations with `core/naming.py` (extrude, offset, fillet).
3. Construction planes (store in .blend), snapping, then sketch tools (SKT-*).
4. Extrude sketch profiles; hover pre-highlight and box select.
5. STEP import/export (IO group).

## GUI testing recipe
`apt-get install xvfb xdotool imagemagick libgl1 libegl1 libgl1-mesa-dri libxrender1 libxi6
libxkbcommon0 libsm6 libxfixes3 libxxf86vm1`; `Xvfb :99 -screen 0 1280x800x24`; install a
linux-x64 build (see `scripts/test_local_linux.sh`); start Blender with `--gpu-backend opengl`,
`LIBGL_ALWAYS_SOFTWARE=1` and a `--python` script whose timer executes commands from a file.
Drive with xdotool, capture with `import -window root`.
