"""TK-3: each native host renders into its own Tk root, not the first one created."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

pytest.importorskip("tkinter")

from pyrolyze.api import UIElement
from pyrolyze_tk.native_host import NativeTkinterHost, create_host, reconcile_window_content


@pytest.fixture
def two_hosts() -> Iterator[tuple[NativeTkinterHost, NativeTkinterHost]]:
    hosts: list[NativeTkinterHost] = []
    try:
        hosts.append(create_host("window A"))
        hosts.append(create_host("window B"))
    except Exception as exc:
        for host in hosts:
            host.close()
        pytest.skip(f"Tk root unavailable: {exc}")
    for host in hosts:
        host.root.withdraw()
    try:
        yield hosts[0], hosts[1]
    finally:
        for host in reversed(hosts):
            host.close()


def test_close_delivers_pending_theme_change_before_next_host_runs(two_hosts):
    from tkinter import ttk

    old, replacement = two_hosts
    old.root.update_idletasks()
    delivered = []
    old.root.bind("<<ThemeChanged>>", lambda event: delivered.append(event.widget))
    ttk.Style(old.root).configure("Reload.TLabel", foreground="blue")
    assert not delivered
    old.close()
    assert old.root in delivered
    replacement.root.update_idletasks()


def _label(text: str, slot: str) -> UIElement:
    return UIElement(kind="ttk_Label", props={"text": text}, slot_id=slot, call_site_id=1)


def test_second_host_content_lands_in_its_own_window(
    two_hosts: tuple[NativeTkinterHost, NativeTkinterHost],
) -> None:
    a, b = two_hosts
    reconcile_window_content(a, [_label("content A", "a")])
    reconcile_window_content(b, [_label("content B", "b")])

    assert a.root_widget.winfo_toplevel() is a.root
    assert b.root_widget.winfo_toplevel() is b.root
    assert b.root.winfo_children() == [b.root_widget]
    assert a.root.winfo_children() == [a.root_widget]


def test_rerender_keeps_root_widget_and_master(
    two_hosts: tuple[NativeTkinterHost, NativeTkinterHost],
) -> None:
    _a, b = two_hosts
    reconcile_window_content(b, [_label("one", "b")])
    first = b.root_widget
    reconcile_window_content(b, [_label("two", "b")])

    assert b.root_widget is first
    assert str(b.root_widget.cget("text")) == "two"
    assert b.root_widget.winfo_toplevel() is b.root


def test_author_supplied_master_is_respected(
    two_hosts: tuple[NativeTkinterHost, NativeTkinterHost],
) -> None:
    from tkinter import ttk

    a, b = two_hosts
    frame = ttk.Frame(b.root)
    element = UIElement(
        kind="ttk_Label", props={"text": "x", "master": frame}, slot_id="b", call_site_id=1
    )
    reconcile_window_content(b, [element])

    assert b.root_widget.master is frame
    assert a.root.winfo_children() == []
