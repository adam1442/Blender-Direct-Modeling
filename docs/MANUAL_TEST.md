# Manual checks (Phase 0)

Needs a zip from a green CI run (artifact) or a release.

1. Preferences → Get Extensions → ⌄ → Install from Disk → pick the zip.
   *Expect:* "Blender Direct Modeling" enabled, no console errors.
2. 3D View → `N` → **BDM** tab. *Expect:* "Primitives" with a **Box** button.
3. Click **Box**. *Expect:* a 2 × 2 × 2 box at the 3D cursor.
4. In the lower-left redo panel set Width = 5. *Expect:* box updates, still one object.
5. `Ctrl+Z`. *Expect:* box gone in one step. `Ctrl+Shift+Z`: it returns.
6. Scene → Units → Millimeters, Unit Scale 0.001. Add a box with Width `10mm`.
   *Expect:* the N-panel Item tab shows X = 10 mm.
7. Save, close Blender, reopen. Object Properties → Custom Properties.
   *Expect:* `bdm_brep` starts with `bdm1:`.
8. Enter Edit Mode. *Expect:* a triangulated box with 8 vertices.
9. Disable and re-enable the extension. *Expect:* no errors, one BDM tab.
