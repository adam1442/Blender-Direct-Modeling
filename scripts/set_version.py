#!/usr/bin/env python3
"""Validate a semantic version and write it into blender_manifest.toml."""

import argparse
import re
import sys
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / "src" / "bdm" / "blender_manifest.toml"

# Official pattern from https://semver.org
SEMVER = re.compile(
    r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+([0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?"
)


def is_semver(version):
    return SEMVER.fullmatch(version) is not None


def replace_version(text, version):
    text, count = re.subn(r'(?m)^version = "[^"]*"', f'version = "{version}"', text)
    if count != 1:
        raise ValueError("Manifest must contain exactly one version line")
    return text


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--check", action="store_true", help="validate only")
    args = parser.parse_args()
    if not is_semver(args.version):
        sys.exit(f"::error::'{args.version}' is not a semantic version (e.g. 0.1.0)")
    if args.check:
        return
    text = MANIFEST.read_text(encoding="utf-8")
    MANIFEST.write_text(replace_version(text, args.version), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
