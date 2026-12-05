"""TK-1: the shipped Tk catalog drops tkinter.tix and keeps its public kind names."""

from __future__ import annotations

import json
import platform
from pathlib import Path

import pytest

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


def test_catalog_regenerates_from_discovery() -> None:
    """The committed catalog is exactly what ``--regenerate`` emits from it.

    Discovery reads Python signatures, so this only holds on the Python minor
    version that generated the catalog.
    """
    generated_with = _inventory()["generated_with"]
    assert isinstance(generated_with, dict)
    recorded = str(generated_with["python"]).split(".")[:2]
    if platform.python_version_tuple()[:2] != tuple(recorded):
        pytest.skip(f"catalog generated on Python {generated_with['python']}")
    command = pytest.importorskip("pyrolyze_tools.generate_grouped_native_command")
    from pyrolyze_tools.generate_grouped_native_library import generate_grouped_library_sources
    from pyrolyze_tools.generate_semantic_library import (
        apply_learnings,
        discover_widget_classes,
        load_learnings,
    )
    from pyrolyze_tools.preserve_native_catalog import catalog_kind_names, catalog_source_from_groups

    widgets = apply_learnings(discover_widget_classes("tkinter"), load_learnings("tkinter"))
    sources = generate_grouped_library_sources(
        "tkinter",
        widgets,
        families={widget.public_name: widget.module_name for widget in widgets},
        maximum_kinds=4,
        pinned_kinds=catalog_kind_names(catalog_source_from_groups(GENERATED)),
        environment=generated_with,
    )
    assert command.generation_environment("tkinter").keys() == generated_with.keys()
    assert sorted(sources) == sorted(
        path.relative_to(GENERATED).as_posix()
        for path in GENERATED.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    )
    stale = [name for name, source in sources.items()
             if (GENERATED / name).read_text(encoding="utf-8") != source]
    assert not stale, f"regenerate the Tk catalog; stale: {stale}"
