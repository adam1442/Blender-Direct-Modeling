# Manual checks (Phase 1)

Needs the zip from a green CI run (artifact) or a release.

1. Preferences → Get Extensions → ⌄ → Install from Disk. *Expect:* enabled, no console errors.
2. 3D View → `N` → **BDM**. *Expect:* five primitives, Body group (greyed out), Mesh Quality.
3. Add each primitive. *Expect:* smooth curved faces, crisp edges, no dark patches at
   the sphere poles or cone tip.
4. Add a Torus; change Tube Radius in the redo panel to 2. *Expect:* a clear error, no object.
5. `Ctrl+Z` once after adding a body. *Expect:* it disappears. `Ctrl+Shift+Z`: it returns.
6. `Shift+D` a box, then `Alt+D` another. Select each. *Expect:* three different
   ids at the bottom of the panel.
7. Scale a cylinder to (1, 2, 1), press **Apply Scale**. *Expect:* same look, scale 1,1,1.
   `Ctrl+Z` restores the scale in one step.
8. Set Mesh Quality = Draft, press **Rebuild Mesh** on a sphere. *Expect:* visibly coarser.
9. Units = Millimeters, Unit Scale 0.001; add a box with Width `10mm`. *Expect:* X = 10 mm.
10. Save, restart Blender, reopen. *Expect:* bodies look the same; Rebuild Mesh works.
