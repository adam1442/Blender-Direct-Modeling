#!/usr/bin/env python3
"""Download the pinned Windows wheels and list them in blender_manifest.toml."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WHEELS = ROOT / "src" / "bdm" / "wheels"
MANIFEST = ROOT / "src" / "bdm" / "blender_manifest.toml"

# Every wheel, dependencies included. An unlisted dependency fails the build.
PINS = {
    "cadquery-ocp-novtk": "8.0.1.1.0",
    "cadquery-ocp-proxy": "8.0.1.1.0",
}


def pins_of(filenames):
    result = {}
    for filename in filenames:
        name, version = filename.split("-")[:2]
        result[name.lower().replace("_", "-")] = version
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--python-version", default="3.13")
    args = parser.parse_args()

    WHEELS.mkdir(parents=True, exist_ok=True)
    for old in WHEELS.glob("*.whl"):
        old.unlink()

    subprocess.check_call(
        [
            sys.executable, "-m", "pip", "download",
            "--only-binary=:all:",
            "--platform", "win_amd64",
            "--python-version", args.python_version,
            "--implementation", "cp",
            "--dest", str(WHEELS),
            *[f"{name}=={version}" for name, version in PINS.items()],
        ]
    )

    files = sorted(path.name for path in WHEELS.glob("*.whl"))
    if pins_of(files) != PINS:
        sys.exit(f"Downloaded wheels do not match the pins: {files}")

    block = "wheels = [\n" + "".join(f'  "./wheels/{f}",\n' for f in files) + "]"
    text = MANIFEST.read_text(encoding="utf-8")
    text, count = re.subn(r"(?ms)^wheels = \[.*?^\]", block, text)
    if count != 1:
        sys.exit("Could not find the wheels list in the manifest")
    MANIFEST.write_text(text, encoding="utf-8", newline="\n")
    print("\n".join(files))


if __name__ == "__main__":
    main()
