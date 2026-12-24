"""Architecture and release-tooling checks."""

import ast
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_wheels  # noqa: E402
import set_version  # noqa: E402

from bdm.tools import registry  # noqa: E402


def test_core_never_imports_bpy():
    for path in (ROOT / "src" / "bdm" / "core").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                assert name.split(".")[0] not in {"bpy", "bmesh", "mathutils", "gpu"}, path


def test_registry_rejects_duplicate_ids():
    registry.clear()
    tool = registry.Tool("X-1", "X", "NONE", "G", "bdm.x")
    registry.register(tool)
    with pytest.raises(ValueError):
        registry.register(tool)
    assert registry.grouped() == {"G": [tool]}
    registry.clear()


def test_manifest_lists_pinned_wheels():
    path = ROOT / "src" / "bdm" / "blender_manifest.toml"
    manifest = tomllib.loads(path.read_text(encoding="utf-8"))
    names = [wheel.rsplit("/", 1)[-1] for wheel in manifest["wheels"]]
    assert fetch_wheels.pins_of(names) == fetch_wheels.PINS


@pytest.mark.parametrize("good", ["0.0.1", "0.1.0", "1.2.3-beta.1", "1.0.0+build.5"])
def test_semver_accepted(good):
    assert set_version.is_semver(good)


@pytest.mark.parametrize("bad", ["1.0", "v1.0.0", "01.0.0", "1.0.0-", "1.0.0 ", ""])
def test_semver_rejected(bad):
    assert not set_version.is_semver(bad)


def test_set_version_only_touches_version():
    text = 'schema_version = "1.0.0"\nversion = "0.0.1"\n'
    assert set_version.replace_version(text, "0.2.0") == (
        'schema_version = "1.0.0"\nversion = "0.2.0"\n'
    )


def test_every_listed_license_text_is_present():
    import re
    from pathlib import Path

    folder = Path(__file__).resolve().parents[2] / "src" / "bdm" / "licenses"
    listed = re.findall(r"[\w.-]+\.txt", (folder / "README.txt").read_text(encoding="utf-8"))
    assert len(listed) > 15
    for name in listed:
        assert (folder / name).stat().st_size > 200, name
