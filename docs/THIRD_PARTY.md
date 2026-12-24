# Third-party components

Bundled unmodified from PyPI into the release zip (not committed here):

| Component | Version | License |
|---|---|---|
| cadquery-ocp-novtk (OCP bindings) | 8.0.1.1.0 | Apache-2.0 |
| cadquery-ocp-proxy | 8.0.1.1.0 | Apache-2.0 |
| Open CASCADE Technology (inside the OCP wheel) | 8.0 series | LGPL-2.1 with OCCT exception |

The wheels also bundle native libraries (FreeType, FreeImage, LibRaw, OpenEXR, image
codecs, zlib, zstd, MSVC runtime) and ship **no license files**. The full component list
and texts are in `src/bdm/licenses/` and go into the release zip.

**Before a public release:** have the MSVC runtime terms and the exact bundled library
versions reviewed. The texts were taken from current upstream sources.
