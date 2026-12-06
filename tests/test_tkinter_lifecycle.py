"""Slice 5 lifecycle props reach Tk widgets through the native host."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("tkinter.ttk")

from tkinter import ttk

from pyrolyze.compiler import load_transformed_namespace
from pyrolyze.runtime import RenderContext, dirtyof
from pyrolyze_tk.native_host import NativeTkinterHost, create_host, reconcile_window_content


SOURCE = """
#@pyrolyze
from pyrolyze.api import pyrolyze, use_state
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

calls = []
_set_text = None
_set_shown = None


def _record_mount(widget) -> None:
    calls.append(("mount", widget))


def _record_unmount(widget) -> None:
    calls.append(("unmount", widget))


@pyrolyze
def lifecycle_app() -> None:
    text, set_text = use_state("first")
    shown, set_shown = use_state(True)
    global _set_text, _set_shown
    _set_text = set_text
    _set_shown = set_shown

    with Tk.CTtkFrame():
        if shown:
            Tk.CTtkLabel(text=text, on_mount=_record_mount, on_unmount=_record_unmount)
"""


def _load_component():
    namespace = load_transformed_namespace(
        SOURCE,
        module_name="tests.native_tkinter_lifecycle",
        filename="/virtual/tests/native_tkinter_lifecycle.py",
    )
    return namespace["lifecycle_app"], namespace


@dataclass
class _LifecycleRun:
    host: NativeTkinterHost
    ctx: RenderContext
    namespace: dict[str, Any]

    @property
    def calls(self) -> list[tuple[str, object]]:
        return self.namespace["calls"]

    def pump(self) -> None:
        for _ in range(10):
            self.host.root.update_idletasks()
            self.host.root.update()

    def close(self) -> None:
        self.ctx.close_app_contexts()
        self.host.close()


def _start(title: str) -> _LifecycleRun:
    component, namespace = _load_component()
    try:
        host = create_host(title)
    except Exception as exc:
        pytest.skip(f"Tk root unavailable: {exc}")
    ctx = RenderContext()

    def reconcile_host() -> None:
        reconcile_window_content(host, ctx.committed_ui())

    def post_flush(callback: Callable[[], None]) -> None:
        host.root.after(0, lambda: (callback(), reconcile_host()))

    ctx.set_flush_poster(post_flush)
    ctx.mount(lambda: component._pyrolyze_meta._func(ctx, dirtyof()))
    reconcile_host()
    return _LifecycleRun(host=host, ctx=ctx, namespace=namespace)


def test_native_tkinter_host_calls_on_mount_once_with_the_native_widget() -> None:
    run = _start("Native Tkinter On Mount")
    try:
        run.pump()
        assert [name for name, _widget in run.calls] == ["mount"]
        mounted = run.calls[0][1]
        assert isinstance(mounted, ttk.Label)
        assert str(mounted.cget("text")) == "first"

        run.namespace["_set_text"]("second")
        run.pump()
        assert str(mounted.cget("text")) == "second"
        assert run.calls == [("mount", mounted)]
    finally:
        run.close()


def test_native_tkinter_host_calls_on_mount_and_on_unmount_once_in_order() -> None:
    run = _start("Native Tkinter Lifecycle")
    try:
        run.pump()
        assert [name for name, _widget in run.calls] == ["mount"]
        mounted = run.calls[0][1]

        run.namespace["_set_text"]("second")
        run.pump()
        assert [name for name, _widget in run.calls] == ["mount"]

        run.namespace["_set_shown"](False)
        run.pump()
        assert run.calls == [("mount", mounted), ("unmount", mounted)]
    finally:
        run.close()


def test_native_tkinter_host_close_calls_on_unmount_before_destroying_the_root() -> None:
    run = _start("Native Tkinter Close")
    try:
        run.pump()
        mounted = run.calls[0][1]
        seen_alive: list[bool] = []
        original = run.namespace["_record_unmount"]

        def record_alive(widget) -> None:
            seen_alive.append(bool(widget.winfo_exists()))
            original(widget)

        # Rerender so the label holds the probe as its latest on_unmount.
        run.namespace["_record_unmount"] = record_alive
        run.namespace["_set_text"]("second")
        run.pump()
    finally:
        run.close()
    assert run.calls == [("mount", mounted), ("unmount", mounted)]
    assert seen_alive == [True]
    assert run.host.root_node is None


def test_native_tkinter_host_close_destroys_the_root_when_on_unmount_raises() -> None:
    run = _start("Native Tkinter Close Error")
    run.pump()

    def explode(widget) -> None:
        raise RuntimeError("unmount failed")

    run.namespace["_record_unmount"] = explode
    run.namespace["_set_text"]("second")
    run.pump()
    run.ctx.close_app_contexts()
    with pytest.raises(RuntimeError, match="unmount failed"):
        run.host.close()
    assert run.host.root_node is None
    with pytest.raises(Exception):
        run.host.root.winfo_exists()
