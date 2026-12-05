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


@pytest.mark.xfail(
    reason="needs the core ordered mount to pass non-keyed mount values to add/insert "
    "(lane L25 in pyrolyze)",
    strict=False,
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
