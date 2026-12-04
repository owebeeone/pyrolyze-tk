"""Index-placed children (notebook tabs, paned-window panes) append on Tk 8.6 and 9."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from pyrolyze_tk.generated_library import TkinterUiLibrary


@pytest.fixture
def root() -> Iterator[object]:
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError as error:
        pytest.skip(f"Tk is not available: {error}")
    root.withdraw()
    try:
        yield root
    finally:
        root.destroy()


def _mounted_type(kind: str) -> type:
    module_name, _, class_name = TkinterUiLibrary.WIDGET_SPECS[kind].mounted_type_name.rpartition(".")
    module = __import__(module_name, fromlist=[class_name])
    return getattr(module, class_name)


def test_notebook_insert_at_end_appends(root: object) -> None:
    from tkinter import ttk

    notebook = _mounted_type("Notebook")(root)
    first, second, middle = ttk.Frame(notebook), ttk.Frame(notebook), ttk.Frame(notebook)
    notebook.insert(0, first)
    notebook.insert(1, second)
    notebook.insert(1, middle)
    assert [str(tab) for tab in notebook.tabs()] == [str(first), str(middle), str(second)]


def test_panedwindow_insert_at_end_appends(root: object) -> None:
    from tkinter import ttk

    paned = _mounted_type("Panedwindow")(root)
    first, second, middle = ttk.Frame(paned), ttk.Frame(paned), ttk.Frame(paned)
    paned.insert(0, first)
    paned.insert(1, second)
    paned.insert(1, middle)
    assert [str(pane) for pane in paned.panes()] == [str(first), str(middle), str(second)]
