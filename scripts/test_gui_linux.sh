#!/usr/bin/env bash
# Developer check of modal input and drawing: windowed Blender on an X server
# (Xvfb is enough) driven by Blender's event simulation. Linux only; the
# Windows CI cannot run it (no GPU).
#
#   DISPLAY=:99 scripts/test_gui_linux.sh /path/to/blender-5.3/blender [screenshot dir]
set -euo pipefail
BLENDER=$(realpath "$1")
export BDM_SHOTS=${2:-}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

cp -r "$ROOT/src/bdm" "$WORK/bdm"
rm -rf "$WORK/bdm/wheels"
find "$WORK/bdm" -name __pycache__ -exec rm -rf {} +
CACHE=${BDM_WHEEL_CACHE:-$WORK/wheels}
python3 -m pip download -q --only-binary=:all: --python-version 3.13 --implementation cp \
    --platform manylinux_2_28_x86_64 --platform manylinux_2_31_x86_64 \
    --platform manylinux_2_34_x86_64 --platform manylinux2014_x86_64 \
    --dest "$CACHE" cadquery-ocp-novtk==8.0.1.1.0 cadquery-ocp-proxy==8.0.1.1.0
cp -r "$CACHE" "$WORK/bdm/wheels"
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
"$BLENDER" --command extension build --source-dir "$WORK/bdm" --output-filepath "$WORK/bdm.zip" >/dev/null
"$BLENDER" --command extension install-file --repo user_default --enable "$WORK/bdm.zip" >/dev/null
cd "$ROOT"
"$BLENDER" --gpu-backend opengl --enable-event-simulate --python-exit-code 1 \
    --python "${BDM_GUI_TEST:-tests/gui/interaction.py}" 2>&1 | tee "$WORK/gui.log"
grep -q "GUI TEST PASSED" "$WORK/gui.log"
