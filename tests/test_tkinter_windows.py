"""Exercise declarative Tk windows in both process-wide runtime modes."""

from __future__ import annotations

import os
import subprocess
import sys
from textwrap import dedent

import pytest

pytest.importorskip("tkinter")


@pytest.mark.parametrize("mode", ["transactional", "direct"])
def test_window_root_and_close_requests(mode: str) -> None:
    script = dedent('''
        import tkinter as tk
        from textwrap import dedent

        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        source = """
        from pyrolyze.api import mount, pyrolyze, use_state
        from pyrolyze.windows import Window, WindowRoot, child_windows
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def app(controls):
            open_, set_open = use_state(True)
            pending, set_pending = use_state(False)
            title, set_title = use_state("Editor")
            center, set_center = use_state(True)
            controls.update(set_open=set_open, set_pending=set_pending, set_title=set_title, set_center=set_center)

            with WindowRoot():
                if open_:
                    with Window(title, center=center, on_close_requested=lambda: set_pending(True)):
                        Tk.CTtkLabel(text="Document")
                        if pending:
                            with mount(child_windows):
                                with Window("Discard changes?", on_close_requested=lambda: set_pending(False)):
                                    Tk.CTtkLabel(text="Confirm or cancel")
                Window("Peer")

        @pyrolyze
        def standalone(controls):
            min_width, set_min_width = use_state(300)
            controls["set_min_width"] = set_min_width
            Window("Standalone", min_width=min_width, min_height=220)
        """
        ns = load_transformed_namespace(dedent(source), module_name="tk_windows_test")
        controls = {}
        root = mount_root(ns["app"], controls)
        host = root.host

        def update():
            for _ in range(5):
                host.root.update()

        def request_close(window):
            window.tk.call(window.protocol("WM_DELETE_WINDOW"))

        try:
            host.show()
            update()
            editor, peer = root.windows
            assert root.widget is None
            assert host.root.state() == "withdrawn"
            assert isinstance(editor, tk.Toplevel) and isinstance(peer, tk.Toplevel)
            assert editor.master is host.root and peer.master is host.root
            assert editor.winfo_children()[0].winfo_manager() == "pack"
            assert editor.state() == peer.state() == "normal"
            x = (editor.winfo_screenwidth() - editor.winfo_width()) // 2
            y = (editor.winfo_screenheight() - editor.winfo_height()) // 2
            centered = f"480x320+{x}+{y}"
            assert editor.geometry() == centered
            editor.geometry("+40+60")
            update()
            moved = editor.geometry()
            controls["set_title"]("Document")
            update()
            assert editor.geometry() == moved
            controls["set_center"](False)
            update()
            assert editor.geometry() == moved
            controls["set_center"](True)
            update()
            assert editor.geometry() == centered

            request_close(editor)
            update()
            (confirmation,) = [child for child in editor.winfo_children() if isinstance(child, tk.Toplevel)]
            assert confirmation.title() == "Discard changes?"
            assert str(confirmation.transient()) == str(editor)
            assert editor.state() == confirmation.state() == "normal"

            request_close(confirmation)
            update()
            assert not confirmation.winfo_exists()
            assert root.windows == (editor, peer)

            request_close(peer)
            assert peer.state() == "withdrawn"
            controls["set_title"]("Renamed")
            update()
            assert root.windows == (editor, peer)
            assert editor.title() == "Renamed"
            assert peer.state() == "withdrawn"

            request_close(editor)
            update()
            (confirmation,) = [child for child in editor.winfo_children() if isinstance(child, tk.Toplevel)]
            controls["set_open"](False)
            controls["set_pending"](False)
            update()
            assert root.windows == (peer,)
            assert not editor.winfo_exists() and not confirmation.winfo_exists()

            controls["set_open"](True)
            update()
            new_editor, same_peer = root.windows
            assert new_editor.winfo_exists() and new_editor is not editor
            assert same_peer is peer
            assert not any(isinstance(child, tk.Toplevel) for child in new_editor.winfo_children())
        finally:
            root.close()

        standalone_root = mount_root(ns["standalone"], controls)
        try:
            (standalone,) = standalone_root.windows
            assert standalone_root.widget is standalone
            standalone_root.host.show()
            standalone_root.host.root.update()
            assert standalone.state() == "normal"
            assert standalone.minsize() == (300, 220)
            controls["set_min_width"](520)
            standalone_root.host.root.update()
            assert standalone.winfo_width() >= 520
            assert standalone.minsize() == (520, 220)
            controls["set_min_width"](0)
            standalone_root.host.root.update()
            assert standalone.minsize()[0] < 300 and standalone.minsize()[1] == 220
            request_close(standalone)
            standalone_root.host.show()
            assert standalone.state() == "withdrawn"
        finally:
            standalone_root.close()
    ''')
    result = subprocess.run(
        [sys.executable, "-c", script],
        env={**os.environ, "PYROLYZE_RUNTIME_MODE": mode},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
