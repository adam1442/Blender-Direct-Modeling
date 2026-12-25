# Blender Direct Modeling

A direct-modeling extension for **Blender 5.3, Windows x64**, built on the
OpenCASCADE kernel: the exact B-rep is the model and the Blender mesh is only
its display.

**Status: Phase 5.** Direct Modeling mode with its own interface, sketching and curves,
selection, snapping, transforms, primitives, extrude, push/pull, revolve, booleans, slice,
cut, imprint, fillet/chamfer, offset and delete face. No STEP exchange yet.
See [docs/FEATURES.md](docs/FEATURES.md) and [docs/MANUAL_TEST.md](docs/MANUAL_TEST.md).

## Install
1. Get `Blender-Direct-Modeling-<version>-windows-x64.zip`. No release exists yet, so use the
   `extension` artifact of a green CI run; later releases will appear under
   [Releases](https://github.com/adam1442/Blender-Direct-Modeling/releases).
2. Blender → Edit → Preferences → Get Extensions → ⌄ menu → Install from Disk.
3. Click **Direct Modeling** in the 3D View header.

## Develop
```
python scripts/fetch_wheels.py --python-version 3.13
pip install pytest==8.4.2
pip install --no-index --find-links src/bdm/wheels cadquery-ocp-novtk==8.0.1.1.0   # Windows
python -m pytest tests/unit
blender --command extension build --source-dir src/bdm
```

## Release
GitHub → Actions → **Release** → Run workflow → version `0.1.0`.

## License
GPL-3.0-or-later. Third-party notices: [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).
