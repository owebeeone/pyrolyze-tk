"""TK-2: notebook tabs take a ``text`` mount parameter, so tabs can be titled."""

from __future__ import annotations

import pytest

pytest.importorskip("tkinter")

from pyrolyze.backends.model import MountParamSpec, TypeRef
from pyrolyze.compiler import load_transformed_namespace
from pyrolyze.runtime import RenderContext, dirtyof
from pyrolyze_tk.generated_library import TkinterUiLibrary

SOURCE = """
#@pyrolyze
from pyrolyze.api import mount, pyrolyze
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk


@pyrolyze
def titled_notebook() -> None:
    with Tk.CNotebook():
        with mount(Tk.mounts.tab(text="First")):
            Tk.CTtkFrame()
        with mount(Tk.mounts.tab(text="Second")):
            Tk.CTtkFrame()
"""


def test_notebook_tab_mount_declares_text_param() -> None:
    tab = TkinterUiLibrary.WIDGET_SPECS["Notebook"].mount_points["tab"]
    assert tab.params == (
        MountParamSpec(name="text", annotation=TypeRef("str | None"), keyed=False, default_repr="None"),
    )


def test_tab_text_titles_mounted_tabs() -> None:
    from pyrolyze_tk.native_host import create_host, reconcile_window_content

    component = load_transformed_namespace(
        SOURCE,
        module_name="tests.rr_l27_titled_notebook",
        filename="/virtual/tests/rr_l27_titled_notebook.py",
    )["titled_notebook"]
    try:
        host = create_host("Titled Notebook")
    except Exception as exc:
        pytest.skip(f"Tk root unavailable: {exc}")
    ctx = RenderContext()
    ctx.mount(lambda: component._pyrolyze_meta._func(ctx, dirtyof()))
    try:
        reconcile_window_content(host, ctx.committed_ui())
        notebook = host.root_widget
        assert [notebook.tab(tab, "text") for tab in notebook.tabs()] == ["First", "Second"]
    finally:
        ctx.close_app_contexts()
        host.close()


@pytest.mark.parametrize("explicit_master", [False, True])
def test_nested_notebook_tabs_choose_master(explicit_master: bool) -> None:
    from pyrolyze.api import UIElement
    from pyrolyze_tk.native_host import create_host, reconcile_window_content

    try:
        host = create_host("Nested notebook")
    except Exception as error:
        pytest.skip(f"Tk root unavailable: {error}")
    try:
        page_props = {"master": host.root} if explicit_master else {}
        page = UIElement(kind="ttk_Frame", props=page_props)
        notebook = UIElement(kind="Notebook", props={}, children=(page,))
        frame = UIElement(kind="ttk_Frame", props={}, children=(notebook,))
        reconcile_window_content(host, [frame])
        widget, = host.root_widget.winfo_children()
        tab, = widget.tabs()
        assert widget.nametowidget(tab).master is (host.root if explicit_master else widget)
    finally:
        host.close()
