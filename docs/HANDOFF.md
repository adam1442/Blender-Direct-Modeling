# Handoff after Phase 1

## State
**The Phase 1 code has not been executed.** The agent had no shell: it read the
public repo over the web, wrote files, and could not commit, push or run CI.

Previous phase: CI run 51640778589 on commit 1e26e36 ("init") reports success
with Blender 5.3.1 / Python 3.13. Job logs were not readable, so only the step
conclusions and one notice annotation were seen.

## Apply and push
Copy these over a clone of `main` (same paths), then commit and push:
`src/`, `tests/`, `docs/`, `.github/actions/`, `CHANGELOG.md`.
Do not add `index.html` (preview page only).

## Next steps, in order
1. Push and watch CI. Fix until green. Most likely failure points:
   - `maker.Modified()/Generated()` iteration under OCP 8 (`core/naming.py`);
   - `BRepGProp_Face.Normal`, `GCPnts_TangentialDeflection`, `BinTools` bindings;
   - `test_fillet_history_keeps_faces`: OCCT may report less history than assumed;
   - undo/redo in background mode (a warning annotation means it was skipped;
     a crash would be a Blender limitation, then move it to the manual test);
   - `normals_split_custom_set` on wire-only or pole geometry.
2. Do `docs/MANUAL_TEST.md`; update FEATURES.md from CI and manual results.
3. Replace `LICENSE` with the full GPL-3.0 text
   (`curl -fsSL https://www.gnu.org/licenses/gpl-3.0.txt -o LICENSE`) if still short,
   and check third-party license texts in the built zip (THIRD_PARTY.md).
4. SEL-001 (selection from the id attributes; use `naming.History.remap`),
   XFM-001..003, UI-001, custom icons, modal preview for primitives.

## Known gaps
- Primitives use Blender's redo panel: no modal preview, Enter/Esc or custom icons.
- No tool uses `local_length` yet; the first length-based tool must.
- `fillet_edges` has no UI.
- Construction planes exist only in `core/`; they are not stored in .blend files.
- Mixed solid+wire compounds report as solid.
- Draft quality is not yet used for drag previews (no modal tools).
- Edit Mode changes are not written back to the B-rep and are lost on rebuild.
- Apply Scale on a parent also changes how its children are placed.
