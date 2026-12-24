# Manual checks (Phase 1, Windows)

Get the zip: GitHub → Actions → latest green **CI** run → artifact `extension`
(unzip once; the inner file is the extension zip).

1. Preferences → Get Extensions → ⌄ → Install from Disk → the zip. *Expect:* enabled, no errors.
2. 3D View, `N`, **BDM** tab. *Expect:* Box, Cylinder, Sphere, Cone, Torus, Rebuild Mesh, Apply Scale, Mesh Quality.
3. Click each primitive (move the 3D cursor between clicks). *Expect:* smooth curved faces, sharp edges, no dark patches.
4. Click **Box**, press `F9`, set Width = 5. *Expect:* the box updates.
5. `Ctrl+Z`, then `Ctrl+Shift+Z`. *Expect:* the box disappears and returns in one step each.
6. `S`, `Z`, `3`, `Enter`, then `Ctrl+A` → Scale. *Expect:* shape unchanged on screen; click **Rebuild Mesh**: it stays stretched.
7. `Shift+D`, move, confirm. Select each copy. *Expect:* different "Solid xxxxxxxx" codes in the panel.
8. Tab into Edit Mode, move one vertex, Tab out. *Expect:* warning "Mesh edited"; **Rebuild Mesh** restores the box.
9. Set Mesh Quality = Fine, select a sphere, **Rebuild Mesh**. *Expect:* visibly smoother outline.
10. Save, close Blender, reopen. Select bodies and **Rebuild Mesh**. *Expect:* nothing moves or changes.
11. Scene → Units → Millimeters, add a Box. *Expect:* dimensions shown in mm.
