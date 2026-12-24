# Handoff after Phase 0

## State
All Phase 0 files are written. **None of the code has been executed**, and the
agent that wrote it had no shell: nothing was cloned, committed, pushed or run
in CI. The remote repository was empty when checked.

## Checked against online sources
- Blender 5.3.0 and 5.3.1 exist; 5.3.1 publishes a `.sha256` file.
- Extension CLI commands and manifest fields (Blender manual).
- Wheel versions and dependencies (PyPI). Python 3.13 (secondary sources; CI detects it).
- OCP 8 renames (third-party migration notes, not OCP's own docs).

## Next steps, in order
1. Copy these files into a clone, then:
   ```
   curl -fsSL https://www.gnu.org/licenses/gpl-3.0.txt -o LICENSE
   git add -A
   git commit -m "Phase 0: foundation, CI and release"
   git push origin main
   ```
   Do not add `index.html` or `dist/` (both are ignored). Pushing files under
   `.github/workflows/` needs a token with the `workflow` permission.
2. Watch Actions → CI. Fix until green. Likely failure points:
   OCP call signatures in `core/`, DLL loading of the wheel inside Blender,
   PowerShell quoting in the composite action.
3. Run Actions → Release with version `0.0.1`, draft = true. Check the zip and
   `.sha256` are attached.
4. Inspect the zip for third-party license texts (see THIRD_PARTY.md).
5. Do `docs/MANUAL_TEST.md`, then update the status columns in FEATURES.md.
6. Start Phase 1: SEL-001 (use the id attributes), XFM-001..003, UI-001, custom icons.

## Known gaps
- Box has no modal preview and no custom icon.
- Undo/redo is expected to work but is not tested.
- Editing a BDM object in Edit Mode diverges from its B-rep; it is overwritten on
  the next B-rep operation.
- Applying or scaling object transforms is not reflected in the B-rep.
