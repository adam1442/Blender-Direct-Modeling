# Manual checks (Windows)

Get the zip: GitHub > Actions > latest green **CI** run > artifact `extension` (unzip once).
Preferences > Get Extensions > Install from Disk. *Expect:* enabled, no errors.
Delete the default cube, then 3D View header > **Direct Modeling**.

## Phase 3
Make two boxes: Shift+A > Box, size 2, Enter; move one aside with `G` `X` `4` Enter; add another.

1. `3`, move over a face. *Expect:* light blue highlight. Click, Shift+click another.
2. Drag a box left to right, then right to left. *Expect:* left to right takes only what is
   fully inside; right to left also what it touches. Ctrl+drag draws a lasso.
3. `Alt+Z`, box select again. *Expect:* hidden faces too. `Alt+Z` to switch off.
4. `2`, double-click an edge. *Expect:* its loop. On a filleted edge: the tangent chain.
5. `4`, click a box, `G`. *Expect:* gizmo; nothing moves yet. Drag the blue arrow, then
   type `2*250mm`, Enter. *Expect:* 0.5 m up. `Ctrl+Z` once reverts.
6. `G`, drag a small square (plane) while holding Shift. *Expect:* slow, precise motion.
7. `G`, `P`, click a corner of the box, `G`, hover a corner of the other box, Enter.
   *Expect:* yellow "Endpoint" marker; the corners meet.
8. In `G` > `P`, hover an edge middle, a face, an edge, empty floor.
   *Expect:* Midpoint, On Face, On Edge, Grid markers. `Esc` twice.
9. `R`, drag a ring, type `45`, Enter. `S`, drag an axis box, type `2`, Enter.
   `S` again. *Expect:* panel says uniform.
10. `Shift+D`, `Esc`. *Expect:* no copy. `Shift+D`, `Y`, `3`, Enter. *Expect:* a copy 3 m away.
11. Select two bodies, `Alt+L`, press `Y`, `N`, Enter. *Expect:* aligned with the active one.
12. `3`, click a face, `E`, move, click. *Expect:* extruded; an arrow shows the direction.
13. Set Scene units to millimetres and repeat 5 with `100`. *Expect:* 100 mm.
14. **Exit**. *Expect:* normal Blender; `G` is Blender's Move again.

## Still to check from Phase 2
15. Ctrl+Space (maximize), switch workspace. *Expect:* the toolbar follows.
16. Enter, save, reopen. *Expect:* normal Blender layout.
17. Enter, disable the add-on. *Expect:* normal layout, no crash.
18. Auto Save at 1 minute, stay in the mode 2 minutes. *Expect:* a new `*_autosave.blend`.

Please report GPU drawing glitches, wrong DPI scaling, slow hover or slow box selection,
and double-clicks that are not recognised.
