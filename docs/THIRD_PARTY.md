# Third-party components

Bundled unmodified from PyPI into the release zip (not committed here):

| Component | Version | License |
|---|---|---|
| cadquery-ocp-novtk (OCP bindings) | 8.0.1.1.0 | Apache-2.0 |
| cadquery-ocp-proxy | 8.0.1.1.0 | Apache-2.0 |
| Open CASCADE Technology (inside the OCP wheel) | 8.0 series | LGPL-2.1 with OCCT exception |

License texts:
- https://www.apache.org/licenses/LICENSE-2.0.txt
- https://dev.opencascade.org/resources/licensing

**Open item:** it has not been checked whether the wheels carry all of these
texts (including those for DLLs bundled next to OCCT). Inspect the built zip and
add any missing texts under `src/bdm/licenses/` before the first public release.
