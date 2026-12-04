"""Value props that Tk keeps in variables or widget content mount and update like plain props."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from pyrolyze.api import UIElement
from pyrolyze_tk.engine import MountedWidgetNode, TkinterWidgetEngine
from pyrolyze_tk.generated_library import TkinterUiLibrary


@pytest.fixture
def engine() -> Iterator[TkinterWidgetEngine]:
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError as error:
        pytest.skip(f"Tk is not available: {error}")
    root.withdraw()
    try:
        yield TkinterWidgetEngine(TkinterUiLibrary.WIDGET_SPECS)
    finally:
        root.destroy()


def _mount(engine: TkinterWidgetEngine, kind: str, **props: Any) -> MountedWidgetNode:
    return engine.mount(UIElement(kind=kind, props=props), slot_id=("value", kind), call_site_id=kind)


def _update(engine: TkinterWidgetEngine, node: MountedWidgetNode, **props: Any) -> None:
    engine.update(node, UIElement(kind=node.key.kind, props=props), slot_id=node.key.slot_id,
                  call_site_id=node.key.call_site_id)


def test_entry_text_sets_and_replaces_content(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "ttk_Entry", text="alpha")
    assert node.widget.get() == "alpha"
    _update(engine, node, text="beta")
    assert node.widget.get() == "beta"


def test_checkbutton_checked_tracks_selected_state(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "ttk_Checkbutton", text="Option", checked=True)
    assert node.widget.instate(["selected"])
    _update(engine, node, text="Option", checked=False)
    assert not node.widget.instate(["selected"])


def test_spinbox_from_and_text(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "tkinter_Spinbox", from_=2, to=10, increment=1, text="3")
    assert float(node.widget.cget("from")) == 2
    assert node.widget.get() == "3"
    assert float(engine._read_current_prop_value(node.widget, node.spec, "from_")) == 2


def test_scale_from(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "ttk_Scale", from_=5.0, to=9.0, value=6.0)
    assert float(node.widget.cget("from")) == 5.0
    assert float(node.widget.get()) == 6.0


def test_combobox_text(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "Combobox", values=["a", "b"], text="b")
    assert node.widget.get() == "b"
    _update(engine, node, values=["a", "b"], text="a")
    assert node.widget.get() == "a"


def test_text_content_writes_even_when_disabled(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "Text", text="hello", state="disabled")
    assert node.widget.get("1.0", "end-1c") == "hello"
    _update(engine, node, text="bye", state="disabled")
    assert node.widget.get("1.0", "end-1c") == "bye"
    assert str(node.widget.cget("state")) == "disabled"
