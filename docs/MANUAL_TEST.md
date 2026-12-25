# Manual checks (Windows)

Get the zip: GitHub > Actions > latest green **CI** run > artifact `extension` (unzip once).
Preferences > Get Extensions > Install from Disk. *Expect:* enabled, no errors.
Delete the default cube, then 3D View header > **Direct Modeling**.

## Phase 5: solids and booleans
Start from an empty scene in Direct Modeling, top view (Numpad 7). Ctrl+Z after any step
must undo it in one go.
0. Install, close Blender, start it again: the add-on is still enabled and Window > Toggle System Console shows no `DLL load failed`.
1. Toolbar Solid > Box: click, click the opposite corner, type 2, Enter. The box stands on the grid; corners snap.
2. Orbit. Solid > Cylinder: click the middle of a box **side face**, type 0.3, Enter, type 1, Enter: it sticks out of that face.
3. Press 3, click the box top, E: move the mouse (live preview), press S a few times (one side / symmetric / two sides), type 1, Tab (to Draft), type 15, Enter. Esc in a new run changes nothing.
4. Add a flat box high above. Select a top face below it, E, T, click the upper box, Enter: the face reaches it.
5. Click a top face, P, drag outwards then inwards: material is added or removed. Do it on a round face too: the radius changes.
6. Click a top face, Plane > From Face, draw a circle on it, click inside the circle, P, type -0.5, Enter: a pocket. Again with +0.5: a boss.
7. Toolbar Plane > World XY. Draw a rectangle to the right of the Y axis, click inside it, V: ring preview with a dashed axis. Type 180, Enter. Then try E and click a straight edge as the axis.
8. Two overlapping boxes: press 4, click one, Shift+click the other, Q; U, D, I change the result, K keeps the tool, Enter.
9. Two boxes with a tiny gap (move one by 2.00005): Q, U: the panel explains and offers a fuzzy value; press F, Enter.
10. Two overlapping boxes, Shift+K (slice): separate pieces.
11. Select a box (no curve), K: cut by the plane; type 0.3; press B for above/below; Enter.
12. Draw a line across a box from above (longer than the box). Select line and box (box active), I: face edges appear. Ctrl+Z, then K: two pieces.
13. Save, close, reopen: all bodies are intact and can still be pushed and pulled.
14. Watch for slowness while previewing on your PC and report which tool.

## Phase 4: sketching and curves
1. Install the zip from CI, open the 3D View, press Direct Modeling. Press Numpad 7 for top view.
2. Shift+R, click, move: type 4, Tab, type 3, Enter. A 4 x 3 rectangle with a grey face appears.
3. C, click inside the rectangle, move, click: the face now has a hole. Ctrl+Z removes circle and hole together.
4. L, draw a line across the rectangle: two faces. Press 3, click one, E, type 2, Enter: a solid appears.
5. T, click a line piece past a crossing (it turns red), Enter. Shift+T, click near a short end to extend it.
6. 4, click the rectangle, Shift+O, move outside, type 0.5, Enter. Then Shift+B, type 0.3, Enter.
7. 1, click one corner, Alt+B, type 0.3, Enter: only that corner is chamfered.
8. Shift+S, click 4 points, Enter. Toolbar Curve > Edit Spline, drag a point, Enter.
9. Alt+J explodes a selected curve; select all pieces, J joins them.
10. Toolbar Plane > World XZ, draw a circle; Shift+V looks straight at it. Select a flat face of a solid, Plane > From Face, draw on it.
11. Select a curve, Shift+X: dashed pink, and it no longer bounds a face.
12. Polyline (Shift+L): Backspace removes a point, C closes, right click finishes, Esc leaves nothing.
13. Save, close, reopen: curves, faces and the active plane are still there.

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
