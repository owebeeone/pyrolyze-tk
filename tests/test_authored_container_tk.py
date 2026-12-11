"""Authored ``@pyrolyze`` containers whose root comes from a nested component call.

``with Group(...):`` attaches the with-body to the single native root the helper
produces, after the children the helper put inside that root. Each scenario runs
in both runtime modes, each in its own subprocess.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("tkinter.ttk")

_MODES = ("transactional", "direct")


def _run_tk(script: str, mode: str) -> None:
    env = dict(os.environ)
    env["PYROLYZE_RUNTIME_MODE"] = mode
    proc = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"Tk {mode} subprocess failed (rc={proc.returncode})\n"
            f"--- STDOUT ---\n{proc.stdout}\n--- STDERR ---\n{proc.stderr}"
        )


@pytest.mark.parametrize("mode", _MODES)
def test_tk_authored_container_attaches_body_to_nested_root(mode: str) -> None:
    _run_tk(
        """
        import tkinter as tk
        from tkinter import ttk
        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import keyed, mount, pyrolyze, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def Group(title, ctrl):
            n, set_n = use_state(0)
            ctrl["set_group_n"] = set_n
            with Tk.CLabelFrame(text=f"{title}:{n}"):
                with mount(Tk.mounts.pack(side="top", fill="x")):
                    Tk.CTtkLabel(text="header")

        @pyrolyze
        def Section(title, ctrl):
            Group(title, ctrl)

        @pyrolyze
        def app(ctrl):
            title, set_title = use_state("About")
            body, set_body = use_state("b0")
            extra, set_extra = use_state(False)
            items, set_items = use_state(("x", "y"))
            show, set_show = use_state(True)
            ctrl.update(
                set_title=set_title,
                set_body=set_body,
                set_extra=set_extra,
                set_items=set_items,
                set_show=set_show,
            )
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="top", fill="x")):
                    if show:
                        with Section(title, ctrl):
                            with mount(Tk.mounts.pack(side="top", fill="x")):
                                Tk.CTtkLabel(text=body)
                                if extra:
                                    Tk.CTtkLabel(text="extra")
                                for it in keyed(items, lambda x: x):
                                    Tk.CTtkLabel(text=f"item:{it}")
                    Tk.CTtkLabel(text="tail")
        '''

        ns = load_transformed_namespace(
            SOURCE,
            module_name="tests.tk_authored_container",
            filename="/virtual/tests/tk_authored_container.py",
        )
        ctrl = {}
        root = mount_root(ns["app"], ctrl, title="Authored container")

        def pump():
            for _ in range(5):
                root.host.root.update()

        def group_of(frame):
            groups = [w for w in frame.winfo_children() if isinstance(w, tk.LabelFrame)]
            return groups[0] if groups else None

        def texts(group):
            # Packed order is the visual order of the with-body inside the group.
            return [str(w.cget("text")) for w in group.pack_slaves()]

        try:
            frame = root.widget
            group = group_of(frame)
            assert group is not None
            assert str(group.cget("text")) == "About:0"
            assert texts(group) == ["header", "b0", "item:x", "item:y"]
            body = group.pack_slaves()[1]

            ctrl["set_title"]("Settings")
            pump()
            assert group_of(frame) is group
            assert str(group.cget("text")) == "Settings:0"
            assert group.pack_slaves()[1] is body
            assert texts(group) == ["header", "b0", "item:x", "item:y"]

            ctrl["set_body"]("b1")
            pump()
            assert group.pack_slaves()[1] is body
            assert texts(group) == ["header", "b1", "item:x", "item:y"]

            ctrl["set_extra"](True)
            ctrl["set_items"](("y", "z", "x"))
            pump()
            assert texts(group) == ["header", "b1", "extra", "item:y", "item:z", "item:x"]

            ctrl["set_group_n"](4)
            pump()
            assert group_of(frame) is group
            assert str(group.cget("text")) == "Settings:4"
            assert group.pack_slaves()[1] is body
            assert texts(group) == ["header", "b1", "extra", "item:y", "item:z", "item:x"]

            ctrl["set_extra"](False)
            pump()
            assert texts(group) == ["header", "b1", "item:y", "item:z", "item:x"]

            ctrl["set_show"](False)
            pump()
            assert group_of(frame) is None
            ctrl["set_show"](True)
            pump()
            group = group_of(frame)
            assert group is not None and str(group.cget("text")) == "Settings:0"
            assert texts(group) == ["header", "b1", "item:y", "item:z", "item:x"]
            assert [str(w.cget("text")) for w in frame.pack_slaves() if isinstance(w, ttk.Label)] == ["tail"]
            assert frame.pack_slaves()[0] is group
        finally:
            root.close()
        """,
        mode,
    )


@pytest.mark.parametrize("mode", _MODES)
def test_tk_authored_container_root_switch_keeps_body(mode: str) -> None:
    _run_tk(
        """
        import tkinter as tk
        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import mount, pyrolyze, use_effect, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def Panel(framed):
            if framed:
                Tk.CFrame()
            else:
                Tk.CLabelFrame(text="group")

        @pyrolyze
        def Counter(ctrl):
            n, set_n = use_state(0)
            ctrl["set_counter"] = set_n

            def eff():
                ctrl["log"].append("mount")
                return lambda: ctrl["log"].append("unmount")

            use_effect(eff, deps=())
            Tk.CTtkLabel(text=f"count:{n}")

        @pyrolyze
        def app(ctrl):
            framed, set_framed = use_state(False)
            body, set_body = use_state("b0")
            ctrl.update(set_framed=set_framed, set_body=set_body)
            with Tk.CTtkFrame():
                with mount(Tk.mounts.pack(side="top", fill="x")):
                    with Panel(framed):
                        with mount(Tk.mounts.pack(side="top", fill="x")):
                            Counter(ctrl)
                            Tk.CTtkLabel(text=body)
                    Tk.CTtkLabel(text="tail")
        '''

        ns = load_transformed_namespace(
            SOURCE,
            module_name="tests.tk_authored_container_switch",
            filename="/virtual/tests/tk_authored_container_switch.py",
        )
        ctrl = {"log": []}
        root = mount_root(ns["app"], ctrl, title="Authored container switch")

        def pump():
            for _ in range(5):
                root.host.root.update()

        def panel():
            slaves = root.widget.pack_slaves()
            assert len(slaves) == 2, slaves
            assert str(slaves[1].cget("text")) == "tail"
            return slaves[0]

        def texts(container):
            return [str(w.cget("text")) for w in container.pack_slaves()]

        try:
            group = panel()
            assert isinstance(group, tk.LabelFrame)
            assert texts(group) == ["count:0", "b0"]
            ctrl["set_counter"](2)
            pump()
            assert texts(group) == ["count:2", "b0"]

            ctrl["set_framed"](True)
            pump()
            frame = panel()
            assert type(frame) is tk.Frame
            assert not group.winfo_exists()
            assert all(w.master is frame for w in frame.pack_slaves())
            assert texts(frame) == ["count:2", "b0"]

            ctrl["set_counter"](3)
            ctrl["set_body"]("b1")
            pump()
            assert panel() is frame
            assert texts(frame) == ["count:3", "b1"]

            ctrl["set_framed"](False)
            pump()
            group = panel()
            assert isinstance(group, tk.LabelFrame)
            assert texts(group) == ["count:3", "b1"]
            # The body component kept its state and its effect never re-ran.
            assert ctrl["log"] == ["mount"]
        finally:
            root.close()
        """,
        mode,
    )


@pytest.mark.parametrize("mode", _MODES)
def test_tk_authored_routes_preflight_geometry_managers(mode: str) -> None:
    _run_tk(
        """
        from pyrolyze.compiler import load_transformed_namespace
        from pyrolyze_tk.native_host import mount_root

        SOURCE = '''
        #@pyrolyze
        from pyrolyze.api import advertise_mount, mount, mount_key, pyrolyze, use_state
        from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

        @pyrolyze
        def panel(control):
            geometry, set_geometry = use_state("pack")
            control["set_geometry"] = set_geometry
            with Tk.CFrame():
                if geometry == "grid":
                    advertise_mount("first", target=Tk.mounts.grid(row=0, column=0), expose=True)
                else:
                    advertise_mount("first", target=Tk.mounts.pack(), expose=True)
                if geometry != "pack":
                    advertise_mount("second", target=Tk.mounts.grid(row=1, column=0), expose=True)
                else:
                    advertise_mount("second", target=Tk.mounts.pack(), expose=True)

        @pyrolyze
        def app(control):
            with Tk.CFrame():
                with panel(control):
                    with mount(mount_key("first")):
                        Tk.CTtkLabel(text="First")
                    with mount(mount_key("second")):
                        Tk.CTtkLabel(text="Second")
        '''

        ns = load_transformed_namespace(SOURCE, module_name="tests.tk_authored_geometry")
        control = {}
        root = mount_root(ns["app"], control)
        try:
            (panel,) = root.widget.pack_slaves()
            children = panel.pack_slaves()
            assert [widget.cget("text") for widget in children] == ["First", "Second"]
            control["set_geometry"]("mixed")
            try:
                root.context.run_pending_invalidations()
            except ValueError as error:
                message = str(error)
                assert "panel" in message and "first" in message and "second" in message
                assert "both pack and grid" in message
            else:
                raise AssertionError("mutually exclusive geometry managers were accepted")
            assert panel.pack_slaves() == children
            assert not panel.grid_slaves()
            control["set_geometry"]("grid")
            root.context.run_pending_invalidations()
            root.reconcile()
            assert set(panel.grid_slaves()) == set(children)
            control["set_geometry"]("pack")
            root.context.run_pending_invalidations()
            root.reconcile()
            assert panel.pack_slaves() == children
        finally:
            root.close()
        """,
        mode,
    )
