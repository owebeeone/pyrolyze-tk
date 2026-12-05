"""ENG-7 (Tk half): a re-render of the app's value restores it after a user edit.

Two layers:

* the value-widget contract the engine relies on: the getter reports the live,
  user-edited value, and the setter puts the app's value back without firing the
  widget's command;
* the end-to-end case through the engine, which compares value props against
  the live getter rather than the last prop value (the core half of ENG-7).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest

tkinter = pytest.importorskip("tkinter")

from pyrolyze.api import UIElement
from pyrolyze.backends.model import AccessorKind
from pyrolyze_tk.engine import MountedWidgetNode, TkinterWidgetEngine
from pyrolyze_tk.generated_library import TkinterUiLibrary


@pytest.fixture
def engine() -> Iterator[TkinterWidgetEngine]:
    try:
        root = tkinter.Tk()
    except tkinter.TclError as error:
        pytest.skip(f"Tk is not available: {error}")
    root.withdraw()
    try:
        yield TkinterWidgetEngine(TkinterUiLibrary.WIDGET_SPECS)
    finally:
        root.destroy()


def _replace_entry(widget: Any, text: str) -> None:
    widget.delete(0, "end")
    widget.insert(0, text)


def _replace_text(widget: Any, text: str) -> None:
    widget.delete("1.0", "end")
    widget.insert("1.0", text)


# (kind, extra props, value prop, app value, user edit, value after the edit)
_CASES: tuple[tuple[str, dict[str, Any], str, Any, Callable[[Any], None], Any], ...] = (
    ("ttk_Checkbutton", {"text": "Opt"}, "checked", False, lambda w: w.invoke(), True),
    ("ttk_Entry", {}, "text", "app", lambda w: _replace_entry(w, "user"), "user"),
    (
        "tkinter_Spinbox",
        {"from_": 0, "to": 10, "increment": 1},
        "text",
        "3",
        lambda w: w.invoke("buttonup"),
        "4",
    ),
    ("Combobox", {"values": ["a", "b"]}, "text", "a", lambda w: w.set("b"), "b"),
    ("Text", {}, "text", "app", lambda w: _replace_text(w, "user"), "user"),
    ("ttk_Scale", {"from_": 0.0, "to": 10.0}, "value", 3.0, lambda w: w.set(7.0), 7.0),
)
_IDS = [case[0] for case in _CASES]


def _mount(engine: TkinterWidgetEngine, kind: str, props: dict[str, Any]) -> MountedWidgetNode:
    return engine.mount(UIElement(kind=kind, props=props), slot_id=("eng7", kind), call_site_id=kind)


def _update(engine: TkinterWidgetEngine, node: MountedWidgetNode, props: dict[str, Any]) -> None:
    engine.update(
        node,
        UIElement(kind=node.key.kind, props=props),
        slot_id=node.key.slot_id,
        call_site_id=node.key.call_site_id,
    )


def _apply(node: MountedWidgetNode, prop: str, value: Any) -> None:
    spec = node.spec.props[prop]
    if spec.setter_kind is AccessorKind.METHOD:
        getattr(node.widget, spec.setter_name)(value)
    else:
        node.widget.configure(**{prop: value})


def _live(engine: TkinterWidgetEngine, node: MountedWidgetNode, prop: str) -> Any:
    return engine._read_current_prop_value(node.widget, node.spec, prop)


@pytest.mark.parametrize(("kind", "extra", "prop", "app_value", "edit", "edited"), _CASES, ids=_IDS)
def test_getter_reports_user_edit_and_setter_restores_app_value(
    engine: TkinterWidgetEngine,
    kind: str,
    extra: dict[str, Any],
    prop: str,
    app_value: Any,
    edit: Callable[[Any], None],
    edited: Any,
) -> None:
    node = _mount(engine, kind, {**extra, prop: app_value})
    assert _live(engine, node, prop) == app_value

    edit(node.widget)
    assert _live(engine, node, prop) == edited

    _apply(node, prop, app_value)
    assert _live(engine, node, prop) == app_value


def test_restoring_checked_does_not_fire_command(engine: TkinterWidgetEngine) -> None:
    calls: list[str] = []
    node = _mount(engine, "ttk_Checkbutton", {"text": "Opt", "checked": False})
    node.widget.configure(command=lambda: calls.append("command"))
    node.widget.invoke()
    assert calls == ["command"]
    node.widget.set_checked(False)
    assert calls == ["command"]
    assert not node.widget.instate(["selected"])


# ttk_Scale's ``value`` is a Tk configure option, not a method-backed value
# prop, so the core engine does not compare it against the live value.
_RERENDER_CASES = [
    pytest.param(
        *case,
        id=case[0],
        marks=pytest.mark.xfail(
            reason="ttk_Scale.value is not a value prop (TK_CONFIG getter), so the "
            "engine skips an update equal to the last applied value",
            strict=False,
        ),
    )
    if case[0] == "ttk_Scale"
    else pytest.param(*case, id=case[0])
    for case in _CASES
]


@pytest.mark.parametrize(("kind", "extra", "prop", "app_value", "edit", "edited"), _RERENDER_CASES)
def test_rerender_of_same_value_restores_it_after_user_edit(
    engine: TkinterWidgetEngine,
    kind: str,
    extra: dict[str, Any],
    prop: str,
    app_value: Any,
    edit: Callable[[Any], None],
    edited: Any,
) -> None:
    node = _mount(engine, kind, {**extra, prop: app_value})
    edit(node.widget)
    assert _live(engine, node, prop) == edited

    _update(engine, node, {**extra, prop: app_value})
    assert _live(engine, node, prop) == app_value
