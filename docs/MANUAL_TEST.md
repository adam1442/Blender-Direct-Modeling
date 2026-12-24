# Manual checks (Phase 2, Windows)

Get the zip: GitHub > Actions > latest green **CI** run > artifact `extension` (unzip once).
Preferences > Get Extensions > Install from Disk. *Expect:* enabled, no errors.

1. 3D View header > **Direct Modeling**. *Expect:* own toolbar left, mode bar top, status bar bottom; Blender's toolbar hidden.
2. Select the default cube, press `X`. It is deleted (it is not a BDM body; that is fine).
3. Solid > Box. Move the mouse, type `2`, press Enter. *Expect:* live preview, a 2 m box.
4. `3`, click the top face, `E`, drag, type `1`, Enter. *Expect:* box 1 m taller. `Ctrl+Z` once reverts; `Ctrl+Shift+Z` redoes.
5. `2`, click an edge, `B`, type `0.3`, right-click. `C` while active switches to chamfer.
6. `3`, click the rounded face, `X`. *Expect:* face removed, sharp edge back.
7. `3`, click a face, `O`, drag, `Esc`. *Expect:* nothing changes.
8. Shift+A > Cylinder, set radius `0.5`. `4`, `G`, `Z`, `1.5`, Enter.
9. Click the cylinder, Shift+click the box (box last), `Q`, try `U` `I` `D`, Enter. *Expect:* hole; one `Ctrl+Z` brings both back.
10. `G` `X` `2` Enter; `R` `Z` `45` Enter; `S` `X` `2` Enter.
11. `F`, type `sph`, Enter. Orbit, pan and zoom as usual in and out of tools.
12. Hover toolbar buttons (tooltips with hotkeys); shrink the window or raise Resolution Scale, scroll the toolbar with the wheel.
13. Ctrl+Space (maximize), switch workspace. *Expect:* the toolbar follows.
14. **Exit**. *Expect:* toolbar, tool settings, gizmo, overlay text and workspace as before; `G` is Blender's Move again.
15. Enter, save, reopen the file. *Expect:* normal Blender layout.
16. Enter, then disable the add-on. *Expect:* normal layout, no crash.
17. Set Auto Save to 1 minute, stay in the mode 2 minutes. *Expect:* a new `*_autosave.blend` in the temp folder.

Please report GPU drawing glitches, wrong DPI scaling and slow previews.
