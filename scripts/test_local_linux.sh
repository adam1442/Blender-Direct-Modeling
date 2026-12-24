#!/usr/bin/env bash
# Developer check on Linux: build a throw-away linux-x64 copy of the extension,
# install it into a clean Blender profile and run the headless Blender tests.
# The shipped extension is Windows only; CI on Windows remains the proof.
#
#   scripts/test_local_linux.sh /path/to/blender-5.3/blender
set -euo pipefail
BLENDER=$(realpath "$1")
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

cp -r "$ROOT/src/bdm" "$WORK/bdm"
rm -rf "$WORK/bdm/wheels"
find "$WORK/bdm" -name __pycache__ -exec rm -rf {} +
python3 -m pip download -q --only-binary=:all: --python-version 3.13 --implementation cp \
    --platform manylinux_2_28_x86_64 --platform manylinux_2_31_x86_64 \
    --platform manylinux_2_34_x86_64 --platform manylinux2014_x86_64 \
    --dest "$WORK/bdm/wheels" cadquery-ocp-novtk==8.0.1.1.0 cadquery-ocp-proxy==8.0.1.1.0
python3 - "$WORK/bdm" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
wheels = "".join(f'  "./wheels/{p.name}",\n' for p in sorted((root / "wheels").glob("*.whl")))
manifest = root / "blender_manifest.toml"
text = re.sub(r"(?ms)^wheels = \[.*?^\]", f"wheels = [\n{wheels}]", manifest.read_text())
manifest.write_text(text.replace('["windows-x64"]', '["linux-x64"]'))
PY

export BLENDER_USER_RESOURCES="$WORK/profile"
mkdir -p "$BLENDER_USER_RESOURCES"
"$BLENDER" --command extension build --source-dir "$WORK/bdm" --output-filepath "$WORK/bdm.zip"
"$BLENDER" --command extension install-file --repo user_default --enable "$WORK/bdm.zip"
cd "$ROOT"
for test in tests/blender/*.py; do
    echo "== $test"
    "$BLENDER" --background --python-exit-code 1 --python "$test"
done
