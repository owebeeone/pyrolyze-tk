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


def test_tk_direct_native_fault_closes_the_root() -> None:
    _run_direct(
        """
        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import mount, pyrolyze, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def app(ctrl) -> None:
            v, set_v = use_state(0)
            ctrl["set_v"] = set_v
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="top", fill="x")):
                    Tk.CTtkLabel(text=f"v:{v}")
        '''
        ns = load_transformed_namespace(
            SOURCE, module_name="tests.tk_direct_fault", filename="/virtual/tests/tk_direct_fault.py"
        )
        ctrl = {"fault": False}
        root = mount_root(ns["app"], ctrl)
        tk_root = root.host.root
        reported = []
        tk_root.report_callback_exception = lambda exc, val, tb: reported.append(f"{exc.__name__}: {val}")
        store = root.context.app_context_store
        engine = root.context.engine
        original_patch = engine.direct_patch_props

        def faulty_patch(node, kind, props):
            if ctrl["fault"]:
                raise RuntimeError("forced native fault")
            return original_patch(node, kind, props)

        engine.direct_patch_props = faulty_patch
        try:
            ctrl["fault"] = True
            ctrl["set_v"](1)
            tk_root.update()
            assert reported == ["RuntimeError: forced native fault"], reported
            assert root.context.retired_on_fault
            assert root.closed
            assert store._closed
            assert root.host.root_node is None
            assert root.widget is None
        finally:
            root.close()
        """
    )


def test_tk_direct_poll_survives_flush_errors_and_keeps_order() -> None:
    _run_direct(
        """
        import threading
        import time

        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import mount, pyrolyze, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def app(ctrl) -> None:
            x, set_x = use_state(0)
            ctrl["set_x"] = set_x
            if x == 1:
                raise RuntimeError("transient body error")
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="top", fill="x")):
                    Tk.CTtkLabel(text=f"x:{x}")
        '''
        ns = load_transformed_namespace(
            SOURCE, module_name="tests.tk_direct_poll", filename="/virtual/tests/tk_direct_poll.py"
        )
        ctrl = {}
        root = mount_root(ns["app"], ctrl)
        tk_root = root.host.root
        errors = []
        tk_root.report_callback_exception = lambda exc, val, tb: errors.append(f"{exc.__name__}: {val}")

        def pump(seconds=0.3):
            end = time.time() + seconds
            while time.time() < end:
                tk_root.update()
                time.sleep(0.005)

        def from_worker(value):
            worker = threading.Thread(target=lambda: ctrl["set_x"](value))
            worker.start()
            worker.join()

        try:
            label = root.widget.winfo_children()[0]
            from_worker(1)
            pump()
            assert errors == ["RuntimeError: transient body error"], errors
            assert root._poll_job is not None
            assert str(label.cget("text")) == "x:0"

            from_worker(2)
            pump()
            assert str(label.cget("text")) == "x:2"
            assert root._pending.qsize() == 0

            ctrl["set_x"](3)
            pump()
            assert str(label.cget("text")) == "x:3"
            assert errors == ["RuntimeError: transient body error"], errors
        finally:
            root.close()
        """
    )


def test_tk_direct_container_remount_recreates_children_under_new_master() -> None:
    # No catalog Tk container has an author-reachable remount prop, so the
    # remount is forced by making the engine report one for the inner frame.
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
        def counter(ctrl) -> None:
            n, set_n = use_state(0)
            ctrl["set_n"] = set_n
            Tk.CTtkLabel(text=f"n:{n}")

        @pyrolyze
        def app(ctrl) -> None:
            pad, set_pad = use_state(1)
            ctrl["set_pad"] = set_pad
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="top", fill="x")):
                    with Tk.CTtkFrame(padding=pad):
                        with mount(Tk.mounts.pack(side="top", fill="x")):
                            counter(ctrl)
        '''
        ns = load_transformed_namespace(
            SOURCE, module_name="tests.tk_direct_remount", filename="/virtual/tests/tk_direct_remount.py"
        )
        ctrl = {}
        root = mount_root(ns["app"], ctrl)
        tk_root = root.host.root
        engine = root.context.engine
        original_patch = engine.direct_patch_props
        force = {"remount": False}

        def patch(node, kind, props):
            if force["remount"] and kind == "ttk_Frame" and "padding" in props:
                force["remount"] = False
                return True
            return original_patch(node, kind, props)

        engine.direct_patch_props = patch
        try:
            ctrl["set_n"](5)
            tk_root.update()
            outer = root.widget
            (old_inner,) = outer.winfo_children()
            (old_label,) = old_inner.winfo_children()
            assert str(old_label.cget("text")) == "n:5"

            force["remount"] = True
            ctrl["set_pad"](2)
            tk_root.update()
            (new_inner,) = outer.winfo_children()
            assert new_inner is not old_inner
            assert not old_inner.winfo_exists()
            (new_label,) = new_inner.winfo_children()
            assert isinstance(new_label, ttk.Label)
            assert new_label.master is new_inner
            assert new_label.winfo_manager() == "pack"
            assert str(new_label.cget("text")) == "n:5"

            ctrl["set_n"](6)
            tk_root.update()
            assert str(new_label.cget("text")) == "n:6"
        finally:
            root.close()
        """
    )
