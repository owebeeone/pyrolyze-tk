"""TK-2: a radio button whose selection follows a plain ``checked`` prop.

The shipped catalog still mounts ``ttk_Radiobutton`` as ``tkinter.ttk.Radiobutton``
without a ``checked`` prop; ``_value_radio_specs`` applies the catalog change that
lane L27 regenerates (value-widget type plus a method-backed ``checked`` prop), so
these tests pin the widget's behaviour through the engine ahead of that change.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from typing import Any

import pytest

tkinter = pytest.importorskip("tkinter")

from frozendict import frozendict

from pyrolyze.api import UIElement
from pyrolyze.backends.model import AccessorKind, PropMode, TypeRef, UiPropSpec
from pyrolyze_tk.engine import MountedWidgetNode, TkinterWidgetEngine
from pyrolyze_tk.generated_library import TkinterUiLibrary
from pyrolyze_tk.value_widgets import ValueRadiobutton


def _value_radio_specs() -> dict[str, Any]:
    specs = dict(TkinterUiLibrary.WIDGET_SPECS)
    radio = specs["ttk_Radiobutton"]
    checked = UiPropSpec(
        name="checked",
        annotation=TypeRef("bool"),
        mode=PropMode.CREATE_UPDATE,
        setter_kind=AccessorKind.METHOD,
        setter_name="set_checked",
        getter_kind=AccessorKind.METHOD,
        getter_name="get_checked",
    )
    specs["ttk_Radiobutton"] = dataclasses.replace(
        radio,
        mounted_type_name="pyrolyze_tk.value_widgets.ValueRadiobutton",
        props=frozendict({**radio.props, "checked": checked}),
    )
    return specs


@pytest.fixture
def root() -> Iterator[Any]:
    try:
        tk_root = tkinter.Tk()
    except tkinter.TclError as error:
        pytest.skip(f"Tk is not available: {error}")
    tk_root.withdraw()
    try:
        yield tk_root
    finally:
        tk_root.destroy()


@pytest.fixture
def engine(root: Any) -> TkinterWidgetEngine:
    return TkinterWidgetEngine(_value_radio_specs())


def _mount(engine: TkinterWidgetEngine, slot: str, **props: Any) -> MountedWidgetNode:
    element = UIElement(kind="ttk_Radiobutton", props=props)
    return engine.mount(element, slot_id=("radio", slot), call_site_id=slot)


def _update(engine: TkinterWidgetEngine, node: MountedWidgetNode, **props: Any) -> None:
    engine.update(
        node,
        UIElement(kind="ttk_Radiobutton", props=props),
        slot_id=node.key.slot_id,
        call_site_id=node.key.call_site_id,
    )


def test_checked_prop_selects_and_clears(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "a", text="A", value="A", checked=True)
    assert isinstance(node.widget, ValueRadiobutton)
    assert node.widget.instate(["selected"])
    _update(engine, node, text="A", value="A", checked=False)
    assert not node.widget.instate(["selected"])
    _update(engine, node, text="A", value="A", checked=True)
    assert node.widget.instate(["selected"])


def test_unchecked_by_default_and_buttons_are_independent(engine: TkinterWidgetEngine) -> None:
    # Plain ttk radio buttons share one global variable; value radios do not.
    first = _mount(engine, "a", text="A", value="A", checked=True)
    second = _mount(engine, "b", text="B", value="B")
    assert first.widget.instate(["selected"])
    assert not second.widget.instate(["selected"])
    _update(engine, second, text="B", value="B", checked=True)
    assert first.widget.instate(["selected"])
    assert second.widget.instate(["selected"])


def test_empty_value_is_not_selected_until_checked(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "e", text="", value="", checked=False)
    assert not node.widget.get_checked()
    _update(engine, node, text="", value="", checked=True)
    assert node.widget.get_checked()
    _update(engine, node, text="", value="", checked=False)
    assert not node.widget.get_checked()


def test_user_click_reads_back_as_checked(engine: TkinterWidgetEngine) -> None:
    node = _mount(engine, "c", text="C", value="C", checked=False)
    node.widget.invoke()
    assert node.widget.get_checked()
    assert engine._read_current_prop_value(node.widget, node.spec, "checked") is True


def test_author_variable_groups_buttons(root: Any) -> None:
    shared = tkinter.StringVar(master=root, value="")
    first = ValueRadiobutton(root, text="A", value="A", variable=shared)
    second = ValueRadiobutton(root, text="B", value="B", variable=shared)
    first.set_checked(True)
    assert shared.get() == "A"
    second.set_checked(True)
    assert shared.get() == "B"
    assert not first.get_checked()
    # Clearing a button that is not the selected one leaves the group alone.
    first.set_checked(False)
    assert shared.get() == "B"
    second.set_checked(False)
    assert shared.get() == ""
