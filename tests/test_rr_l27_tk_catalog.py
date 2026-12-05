"""TK-1: the shipped Tk catalog drops tkinter.tix and keeps its public kind names."""

from __future__ import annotations

import json
import platform
from pathlib import Path
import subprocess
import sys

import pytest

import pyrolyze
import pyrolyze_tk
from pyrolyze_tk._generated.index import ENTRIES

GENERATED = Path(pyrolyze_tk.__file__).parent / "_generated"


def _inventory() -> dict[str, object]:
    return json.loads((GENERATED / "inventory.json").read_text(encoding="utf-8"))


def test_catalog_has_no_tix_or_private_kinds() -> None:
    assert not [kind for kind, entry in ENTRIES.items() if entry.family == "tkinter.tix"]
    assert not [kind for kind, entry in ENTRIES.items() if kind.startswith("_") or entry.public_name.startswith("C_")]
    assert len(ENTRIES) == 40


@pytest.mark.parametrize(
    ("kind", "public_name"),
    [
        ("tkinter_LabelFrame", "CLabelFrame"),
        ("tkinter_PanedWindow", "CPanedWindow"),
        ("scrolledtext_ScrolledText", "CScrolledtextScrolledText"),
    ],
)
def test_public_kind_names_survive_dropping_tix(kind: str, public_name: str) -> None:
    assert ENTRIES[kind].public_name == public_name


def test_inventory_records_generating_versions() -> None:
    generated_with = _inventory()["generated_with"]
    assert isinstance(generated_with, dict)
    assert set(generated_with) == {"python", "tk"}


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }


def test_catalog_regenerates_from_discovery(tmp_path: Path) -> None:
    """The committed catalog is exactly what ``--regenerate`` emits from it.

    The generator lives in the ``pyrolyze`` checkout's ``pyrolyze_tools/``
    (CRUFT-22), so this runs its Tk command from there; it is skipped when
    ``pyrolyze`` is not installed from a checkout. Discovery reads Python
    signatures, so this only holds on the Python minor version that generated
    the catalog, and ``generated_with`` is compared by key only.
    """
    generated_with = _inventory()["generated_with"]
    assert isinstance(generated_with, dict)
    recorded = str(generated_with["python"]).split(".")[:2]
    if platform.python_version_tuple()[:2] != tuple(recorded):
        pytest.skip(f"catalog generated on Python {generated_with['python']}")
    core = Path(pyrolyze.__file__).resolve().parents[2]
    if not (core / "pyrolyze_tools" / "generate_grouped_tk_library.py").is_file():
        pytest.skip("the pyrolyze generator checkout is not available")

    staging = tmp_path / "tk"
    subprocess.run(
        [sys.executable, "-m", "pyrolyze_tools.generate_grouped_tk_library",
         "--maximum-kinds", "4", "--staging-dir", str(staging),
         "--accepted-catalog", str(GENERATED), "--regenerate"],
        cwd=core, check=True,
    )
    expected, actual = _files(GENERATED), _files(staging)
    assert sorted(actual) == sorted(expected)
    expected_inventory = json.loads(expected.pop("inventory.json"))
    actual_inventory = json.loads(actual.pop("inventory.json"))
    assert actual_inventory.pop("generated_with").keys() == expected_inventory.pop("generated_with").keys()
    assert actual_inventory == expected_inventory
    stale = [name for name, payload in actual.items() if expected[name] != payload]
    assert not stale, f"regenerate the Tk catalog; stale: {stale}"
