"""Exercise the Magic Tabs Inspector through real Tk notebooks and windows."""

from __future__ import annotations

import os
import subprocess
import sys
from textwrap import dedent

import pytest

pytest.importorskip("tkinter")


@pytest.mark.parametrize("case", ["lifetime", "selection", "replace_float", "replace_workbench", "no_outlet"])
def test_magic_tabs_native_inspector(case: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", dedent(_HARNESS + _CASES[case])],
        env={**os.environ, "PYROLYZE_RUNTIME_MODE": "transactional"},
        capture_output=True,
        text=True,
        check=False,
        timeout=25,
    )
    assert result.returncode == 0, result.stdout + result.stderr


_HARNESS = '''
import tkinter as tk
from tkinter import ttk

from pyrolyze.compiler import load_transformed_namespace
from pyrolyze.magic_tabs import Applied, Rejected, TabBinding, Workbench, WorkbenchDisposed
from pyrolyze_tk.native_host import mount_root

source = """
from pyrolyze.api import advertise_mount, keyed, mount, mount_key, pyrolyze, use_state
from pyrolyze.magic_tabs import Arrangement, FloatingOutlet, Workbench, WorkbenchView
from pyrolyze.windows import Window, WindowRoot, child_windows
from pyrolyze_tk.extensions.magic_tabs import DockedTabs, FloatingTab
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk


@pyrolyze
def inspector(context):
    edits, set_edits = use_state(0)
    with Tk.CTtkFrame():
        Tk.CTtkLabel(text=context["value"])
        Tk.CTtkButton(text=f"Edits: {edits}", on_command=lambda: set_edits(edits + 1),
                      on_mount=context["mount"], on_unmount=context["unmount"])


@pyrolyze
def surface(desk: Workbench, state: Arrangement):
    with Window("Magic Tabs fixture", width=600):
        with DockedTabs(desk, state):
            for region in keyed(state.regions, key=lambda region: region.id):
                for tab in keyed(region.tabs, key=lambda tab: tab.id):
                    advertise_mount(tab.mount_name, target=mount_key(tab.mount_name), expose=True)
        with mount(child_windows):
            FloatingOutlet(desk)
            for item in keyed(state.floating, key=lambda item: item):
                with FloatingTab(desk, item):
                    advertise_mount(item.tab.mount_name, target=mount_key(item.tab.mount_name), expose=True)


@pyrolyze
def dock_only(desk: Workbench, state: Arrangement):
    with Window("Dock only"):
        with DockedTabs(desk, state):
            for region in keyed(state.regions, key=lambda region: region.id):
                for tab in keyed(region.tabs, key=lambda tab: tab.id):
                    advertise_mount(tab.mount_name, target=mount_key(tab.mount_name), expose=True)


@pyrolyze
def app(desk: Workbench, controls, with_outlet):
    current, set_workbench = use_state(desk)
    controls["replace"] = set_workbench
    with WindowRoot():
        if with_outlet:
            WorkbenchView(current, surface)
        else:
            WorkbenchView(current, dock_only)
"""
ns = load_transformed_namespace(source, module_name="magic_tabs_tk_fixture")
events = []


def bind(request):
    tab_id = request.tab_id
    events.append(("bind", tab_id))
    native_consumers = set()

    def mount(widget):
        native_consumers.add(widget)
        events.append(("mount", tab_id))

    def unmount(widget):
        native_consumers.remove(widget)
        events.append(("unmount", tab_id))

    def release():
        assert not native_consumers, "binding released before its native content unmounted"
        events.append(("release", tab_id))

    context = {"value": request.descriptor, "mount": mount, "unmount": unmount}
    return TabBinding("Inspector", ns["inspector"], context=context, release=release)


def on_closed(event):
    reason = "disposed" if isinstance(event, WorkbenchDisposed) else "closed"
    events.append((reason, event.tab_id))


desk = Workbench(("left", "right"), bind, allow_detach=True, on_closed=on_closed)
controls = {}
errors = []


def show(with_outlet=True):
    global root, window, left, right
    root = mount_root(ns["app"], desk, controls, with_outlet)
    window, = root.windows
    root.host.show()
    root.host.root.report_callback_exception = lambda exc_type, error, traceback: errors.append(error)
    left, right = descendants(window, ttk.Notebook)


def flush():
    for _ in range(5):
        root.host.root.update()
    assert not errors, errors


def open_inspector(descriptor="Loan 842", region="left"):
    result = desk.open(descriptor, region=region)
    assert isinstance(result, Applied), result
    return result.tab_id


def descendants(parent, widget_type):
    for child in parent.winfo_children():
        if isinstance(child, widget_type):
            yield child
        if not isinstance(child, tk.Toplevel):
            yield from descendants(child, widget_type)


def page(notebook):
    return notebook.nametowidget(notebook.select())


def floating():
    host, = (child for child in window.winfo_children() if isinstance(child, tk.Toplevel))
    return host


def edit(parent):
    return next(descendants(parent, ttk.Button))


def context(parent):
    only, = descendants(parent, ttk.Label)
    return only.cget("text")
'''

_CASES = {
    "lifetime": '''
show()
try:
    skipped = open_inspector()
    desk.close(skipped)
    flush()
    assert events == [("bind", skipped), ("release", skipped), ("closed", skipped)]
    assert not left.tabs()

    tab_id = open_inspector()
    flush()
    assert left.tab(left.select(), "text") == "Inspector"
    assert context(page(left)) == "Loan 842"
    edit(page(left)).invoke()
    flush()
    assert edit(page(left)).cget("text") == "Edits: 1"

    assert isinstance(desk.move(tab_id, region="right"), Applied)
    flush()
    assert not left.tabs() and edit(page(right)).cget("text") == "Edits: 1"

    assert isinstance(desk.detach(tab_id), Applied)
    flush()
    host = floating()
    assert str(host.transient()) == str(window) and not right.tabs()
    assert edit(host).cget("text") == "Edits: 1"
    edit(host).invoke()
    flush()
    host.tk.call(host.protocol("WM_DELETE_WINDOW"))
    flush()
    assert not host.winfo_exists()
    assert edit(page(right)).cget("text") == "Edits: 2"
    assert events.count(("bind", tab_id)) == 1 and ("release", tab_id) not in events

    desk.move(tab_id, region="left")
    desk.close(tab_id)
    flush()
    assert not left.tabs() and not right.tabs()
    assert events[-2:] == [("release", tab_id), ("closed", tab_id)]
    assert events.count(("release", tab_id)) == 1

    last = open_inspector()
    flush()
    assert isinstance(desk.detach(last), Applied)
    flush()
    assert floating().winfo_exists()
    root.host.root.after(0, root.host.root.quit)
    root.host.run()
    root.close()
    assert events[-3:] == [("unmount", last), ("release", last), ("disposed", last)]
finally:
    root.close()
''',
    "selection": '''
show()
def hit(notebook, index):
    for y in range(min(40, notebook.winfo_height())):
        for x in range(notebook.winfo_width()):
            if notebook.tk.call(str(notebook), "index", f"@{x},{y}") == index:
                return x, y
    raise AssertionError(right.tabs())


def click(notebook, index, button=1):
    x, y = hit(notebook, index)
    notebook.event_generate(f"<ButtonPress-{button}>", x=x, y=y)
    notebook.event_generate(f"<ButtonRelease-{button}>", x=x, y=y)


try:
    first = open_inspector("first")
    second = open_inspector("second")
    other = open_inspector("other", "right")
    flush()
    assert desk.snapshot.active == other and context(page(left)) == "second"

    before = desk.snapshot
    click(left, 0, button=3)
    flush()
    assert desk.snapshot is before and context(page(left)) == "second"

    click(left, 1)
    flush()
    assert desk.snapshot.active == second and desk.snapshot.revision == before.revision + 1

    left.focus_force()
    flush()
    left.event_generate("<KeyPress-Left>")
    flush()
    assert desk.snapshot.active == first and context(page(left)) == "first"

    left.focus_force()
    flush()
    left.event_generate("<Control-KeyPress-Tab>")
    flush()
    assert desk.snapshot.active == second and context(page(left)) == "second"

    stock = ttk.Notebook(window)
    for title in ("first", "second"):
        stock.add(ttk.Frame(stock), text=title)
    stock.pack()
    stock.select(1)
    flush()
    before = desk.snapshot
    for notebook in (stock, left):
        x, y = hit(notebook, 1)
        notebook.event_generate("<Enter>", x=x, y=y)
        notebook.event_generate("<MouseWheel>", delta=120, x=x, y=y)
    flush()
    expected = (first, second)[stock.index("current")]
    assert left.index("current") == stock.index("current") and desk.snapshot.active == expected
    assert desk.snapshot.revision == before.revision + (expected != second)
    stock.destroy()

    desk.select(first)
    before = desk.snapshot
    flush()
    assert desk.snapshot is before and context(page(left)) == "first"

    desk.move(first, region="left")
    before = desk.snapshot
    flush()
    assert desk.snapshot is before and context(page(left)) == "first"
    assert before.regions[0].tabs[0].id == second

    open_inspector("third")
    flush()
    left.focus_force()
    flush()
    desk.move(second, region="right")
    desk.select(other)
    before = desk.snapshot
    left.event_generate("<KeyPress-Right>")
    assert desk.snapshot is before
    click(left, 0)
    flush()
    assert desk.snapshot is before and context(page(left)) == "third" and context(page(right)) == "other"
finally:
    root.close()
''',
    "replace_float": '''
show()
try:
    tab_id = open_inspector()
    flush()
    assert isinstance(desk.detach(tab_id), Applied)
    flush()
    original = floating()
    old_host = desk.snapshot.floating[0]
    edit(original).invoke()
    flush()

    desk.move(tab_id, region="right")
    desk.detach(tab_id)
    original.tk.call(original.protocol("WM_DELETE_WINDOW"))
    flush()
    replacement = floating()
    assert replacement is not original and desk.snapshot.floating[0].home == "right"
    assert isinstance(desk.request_window_close(old_host), Rejected)
    assert edit(replacement).cget("text") == "Edits: 1"
    replacement.tk.call(replacement.protocol("WM_DELETE_WINDOW"))
    flush()
    assert right.tabs() and desk.snapshot.floating == ()
finally:
    root.close()
''',
    "replace_workbench": '''
show()
try:
    tab_id = open_inspector("first")
    flush()
    edit(page(left)).invoke()
    flush()
    assert edit(page(left)).cget("text") == "Edits: 1"

    successor = Workbench(("left", "right"), bind, allow_detach=True, on_closed=on_closed)
    result = successor.open("second", region="left")
    assert isinstance(result, Applied) and result.tab_id == tab_id
    controls["replace"](successor)
    flush()
    assert desk.snapshot.tabs == () and events.count(("release", tab_id)) == 1

    successor_window, = root.windows
    successor_pane, _ = descendants(successor_window, ttk.Notebook)
    assert context(page(successor_pane)) == "second"
    assert edit(page(successor_pane)).cget("text") == "Edits: 0"
    successor.close(tab_id)
    flush()
    assert events.count(("release", tab_id)) == 2
finally:
    root.close()
''',
    "no_outlet": '''
show(with_outlet=False)
try:
    tab_id = open_inspector()
    flush()
    before = desk.snapshot
    assert isinstance(desk.detach(tab_id), Rejected)
    flush()
    assert desk.snapshot is before and len(left.tabs()) == 1
finally:
    root.close()
''',
}
