"""Direct Mode integration tests for pyrolyze-tk (run in isolated subprocesses)."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("tkinter.ttk")


def _run_direct(script: str) -> None:
    env = dict(os.environ)
    env["PYROLYZE_RUNTIME_MODE"] = "direct"
    proc = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Direct Mode Tk subprocess failed (rc={proc.returncode})\n"
            f"--- STDOUT ---\n{proc.stdout}\n--- STDERR ---\n{proc.stderr}"
        )


def test_tk_mount_root_counter_and_widget_identity() -> None:
    _run_direct(
        """
        from tkinter import ttk
        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze.runtime import DirectRenderContext
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import mount, pyrolyze, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def counter_app(initial: int = 0) -> None:
            count, set_count = use_state(initial)
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="top", fill="x")):
                    Tk.CTtkLabel(text=f"Count: {count}")
                    Tk.CTtkButton(text="Inc", on_command=lambda: set_count(lambda c: c + 1))
        '''

        ns = load_transformed_namespace(
            SOURCE,
            module_name="tests.tk_direct_counter",
            filename="/virtual/tests/tk_direct_counter.py",
        )
        root = mount_root(ns["counter_app"], 5, title="Direct Counter")
        try:
            assert isinstance(root.context, DirectRenderContext)
            frame = root.widget
            assert isinstance(frame, ttk.Frame)
            children = frame.winfo_children()
            label, button = children[0], children[1]
            assert isinstance(label, ttk.Label)
            assert isinstance(button, ttk.Button)
            assert str(label.cget("text")) == "Count: 5"

            button.invoke()
            root.host.root.update()

            assert root.widget is frame
            assert frame.winfo_children()[0] is label
            assert frame.winfo_children()[1] is button
            assert str(label.cget("text")) == "Count: 6"
        finally:
            root.close()
        assert root.closed
        assert root.host.root_node is None
        """
    )


def test_tk_direct_grid_notebook_and_two_coexisting_hosts() -> None:
    _run_direct(
        """
        from tkinter import ttk
        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import mount, pyrolyze, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def tabbed_grid(tag: str) -> None:
            with Tk.CNotebook():
                with mount(Tk.mounts.tab(text=f"{tag}-Grid")):
                    with Tk.CTtkFrame():
                        with mount(Tk.mounts.grid(row=0, column=0)):
                            Tk.CTtkLabel(text=f"{tag}:0,0")
                        with mount(Tk.mounts.grid(row=0, column=1)):
                            Tk.CTtkLabel(text=f"{tag}:0,1")
                with mount(Tk.mounts.tab(text=f"{tag}-Second")):
                    Tk.CTtkFrame()
        '''

        ns = load_transformed_namespace(
            SOURCE,
            module_name="tests.tk_direct_notebook",
            filename="/virtual/tests/tk_direct_notebook.py",
        )
        root_a = mount_root(ns["tabbed_grid"], "A", title="Host A")
        root_b = mount_root(ns["tabbed_grid"], "B", title="Host B")
        try:
            nb_a = root_a.widget
            nb_b = root_b.widget
            assert isinstance(nb_a, ttk.Notebook)
            assert isinstance(nb_b, ttk.Notebook)
            assert nb_a.winfo_toplevel() is root_a.host.root
            assert nb_b.winfo_toplevel() is root_b.host.root
            assert [nb_a.tab(t, "text") for t in nb_a.tabs()] == ["A-Grid", "A-Second"]
            assert [nb_b.tab(t, "text") for t in nb_b.tabs()] == ["B-Grid", "B-Second"]

            grid_frame_b = nb_b.winfo_children()[0]
            labels_b = [w for w in grid_frame_b.winfo_children() if isinstance(w, ttk.Label)]
            assert [str(l.cget("text")) for l in labels_b] == ["B:0,0", "B:0,1"]
            assert all(l.winfo_manager() == "grid" for l in labels_b)
            assert all(l.winfo_toplevel() is root_b.host.root for l in labels_b)
        finally:
            root_b.close()
            root_a.close()
        """
    )


def test_tk_direct_root_replacement_and_controlled_value_restore() -> None:
    _run_direct(
        """
        from tkinter import ttk
        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import mount, pyrolyze, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def switcher() -> None:
            mode, set_mode = use_state("entry")
            tick, set_tick = use_state(0)
            if mode == "entry":
                with Tk.CTtkFrame():
                    with mount(Tk.mounts.pack(side="top")):
                        Tk.CTtkEntry(text="locked")
                        Tk.CTtkButton(text="Ping", on_command=lambda: set_tick(lambda x: x + 1))
                        Tk.CTtkButton(text="Swap", on_command=lambda: set_mode("alt"))
            else:
                Tk.CTtkLabel(text=f"Swapped:{tick}")
        '''

        ns = load_transformed_namespace(
            SOURCE,
            module_name="tests.tk_direct_root_swap",
            filename="/virtual/tests/tk_direct_root_swap.py",
        )
        root = mount_root(ns["switcher"], title="Direct Swap")
        try:
            frame = root.widget
            assert isinstance(frame, ttk.Frame)
            entry, ping_btn, swap_btn = frame.winfo_children()
            assert isinstance(entry, ttk.Entry)
            assert entry.get() == "locked"

            # User edits entry, then another state update rerenders parent: value restores.
            entry.delete(0, "end")
            entry.insert(0, "dirty")
            assert entry.get() == "dirty"
            ping_btn.invoke()
            root.host.root.update()
            assert entry.get() == "locked"

            # Swap root widget kind entirely (ttk.Frame -> ttk.Label).
            swap_btn.invoke()
            root.host.root.update()
            assert isinstance(root.widget, ttk.Label)
            assert root.widget is not frame
            assert str(root.widget.cget("text")) == "Swapped:1"
            assert root.widget.winfo_manager() == "pack"

            # Destroying the Tk window before root.close() must tear down cleanly
            # without raising TclError("application has been destroyed").
            root.host.root.destroy()
        finally:
            root.close()
        assert root.closed
        """
    )
