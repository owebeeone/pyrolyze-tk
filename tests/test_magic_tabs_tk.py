"""Exercise the Magic Tabs Inspector through real Tk notebooks and windows."""

from __future__ import annotations

import os
import subprocess
import sys
from textwrap import dedent

import pytest

pytest.importorskip("tkinter")


@pytest.mark.parametrize("case", ["chooser-location", "splitter", "crowded", "lifetime", "selection", "replace_float", "replace_workbench", "no_outlet", "docking",
                                  "subscriber-failure", "rejected-resize", "clipped-native", "clipped-insertion", "motion"])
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
from pyrolyze.magic_tabs import Applied, LayoutVariant, PaneGroup, Rejected, TabBinding, Workbench, WorkbenchDisposed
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
    return TabBinding("Inspector", ns["inspector"], context=context, context_label=request.descriptor, release=release)


def on_closed(event):
    reason = "disposed" if isinstance(event, WorkbenchDisposed) else "closed"
    events.append((reason, event.tab_id))


desk = Workbench(("left", "right"), bind, allow_detach=True, on_closed=on_closed)
controls = {}
errors = []


def show(with_outlet=True):
    global root, window, left, right
    root = mount_root(ns["app"], desk, controls, with_outlet, configure_store=controls.get("configure"))
    window, = root.windows
    # winfo_containing performs a desktop hit test, including unrelated RDP windows.
    if window.tk.call("tk", "windowingsystem") == "win32":
        window.attributes("-topmost", True)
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


def visible_chooser():
    choices, = (child for child in descendants(window, tk.Listbox) if child.winfo_viewable())
    assert choices.winfo_toplevel() is window
    return choices.master, choices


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
    "motion": '''
from pyrolyze.motion import MOTION_POLICY, LayoutMotion, MotionPolicy
from pyrolyze_tk import motion
from pyrolyze_tk.extensions._tab_strip import set_strip_colors
from time import perf_counter, sleep
motion.reduced_motion = lambda: False
controls["configure"] = lambda s: s.provide(MOTION_POLICY, MotionPolicy(layout=LayoutMotion(duration_ms=620)))
def wait(ms):
    end = perf_counter()+ms/1000
    while perf_counter()<end:
        flush()
        sleep(.004)
    flush()
a,b,c = (open_inspector(k) for k in ("a","b","c"))
show()
try:
    window.geometry("1200x450")
    set_strip_colors(left, {"selected": "#aa5511", "idle": "#223344", "text": "#eeeeee"})
    wait(140)
    strip = motion.state(left).strip
    start = strip.display[c][0]
    assert isinstance(desk.move(c,region="left",before=a), Applied)
    wait(85)
    x,y,w,h = strip.display[c]
    assert strip.targets[c][0] < x < start and strip.canvas.winfo_ismapped()
    fills = {strip.canvas.itemcget(i, "fill") for i in strip.canvas.find_all()}
    assert {"#aa5511", "#223344", "#eeeeee"} <= fills
    assert left.index(f"@{x+w//2},10")==0
    assert ttk.Notebook.index(left,f"@{x+w//2},10") != 0
    strip.canvas.event_generate("<ButtonPress-1>", x=x+w//2, y=10)
    wait(60)
    assert strip.display[c][0] == x
    strip.canvas.event_generate("<ButtonRelease-1>", x=x+w//2, y=10)
    flush()
    assert desk.snapshot.active == c
    assert isinstance(desk.move(c,region="left"), Applied)
    # The previous move may advance while Tk measures the new native order.
    # Compare with the frame the retargeted animation actually starts from.
    flush()
    assert strip.targets[c][0] == start
    x = strip.moves[c].start[0]
    wait(130)
    assert x < strip.display[c][0] < start, (x, strip.display, start, strip.paused, strip.targets)
    wait(650)
    assert strip.display[c][0] == start and not strip.canvas.winfo_ismapped()
    previous = strip.display[b][0]
    assert isinstance(desk.move(a,region="right"), Applied)
    wait(75)
    # Aqua centres the group, so both ends of the animation can be offset.
    assert strip.targets[b][0] < strip.display[b][0] < previous
    motion.reduced_motion = lambda: True
    wait(55)
    assert strip.display == strip.targets and not strip.moves
    motion.reduced_motion = lambda: False
    assert isinstance(desk.move(c,region="left",before=b), Applied)
    wait(55)
    target = left.winfo_rootx()+strip.display[b][0]+8, left.winfo_rooty()+10
    source = motion.state(right).strip.display[a]
    right.event_generate("<ButtonPress-1>", x=source[0]+8, y=source[1]+10)
    for seq in ("<B1-Motion>", "<ButtonRelease-1>"):
        right.event_generate(seq, x=target[0]-right.winfo_rootx(), y=target[1]-right.winfo_rooty(),
                             rootx=target[0], rooty=target[1])
        flush()
    assert tuple(t.id for t in desk.snapshot.regions[0].tabs)==(c,a,b)
finally:
    root.close()
''',
    "crowded": '''
desk = Workbench(("left", "right"), bind, allow_detach=True, on_closed=on_closed, show_tab_chooser=True)
show()
try:
    # Leave room for the selected descriptor even with wide system fonts.
    # Fourteen tabs still overflow the left pane, as checked below.
    window.geometry("620x400")
    ids = [open_inspector("Same" if i < 2 else "Project " + str(i)) for i in range(14)]
    flush()
    button, = (child for child in left.master.winfo_children() if isinstance(child, ttk.Button))
    assert "14" in button.cget("text")
    assert len(left.tabs()) == 14 and left.index("current") == 13
    def visible():
        return [i for i in range(14) if left.tab(i, "state") == "normal"]
    assert 13 in visible() and len(visible()) < 14
    assert "Project 13" in button.cget("text")
    style = ttk.Style(left)
    tab_style = str(left.cget("style")) + ".Tab"
    assert style.lookup(tab_style, "foreground", ("selected",)) != style.lookup(tab_style, "foreground")
    assert style.layout(tab_style)[0][0] != style.layout("TNotebook.Tab")[0][0]
    assert any(left.identify(x, 10) and left.index(f"@{x},10") == 13 for x in range(left.winfo_width()))
    before = desk.snapshot
    button.invoke()
    flush()
    popup, choices = visible_chooser()
    assert choices.size() == 14 and choices.get(0) != choices.get(1)
    assert choices.bbox(13) and "Project 13" in choices.get(13)
    assert any(w.winfo_viewable() for w in popup.winfo_children() if isinstance(w, ttk.Scrollbar))
    choices.focus_force()
    choices.event_generate("<Up>")
    flush()
    assert left.index("current") == 12 and desk.snapshot is before
    choices.event_generate("<Escape>")
    flush()
    assert left.index("current") == 13 and 13 in visible() and desk.snapshot is before
    button.invoke()
    flush()
    choices.focus_force()
    choices.selection_clear(0, "end")
    choices.selection_set(1)
    choices.event_generate("<<ListboxSelect>>")
    flush()
    assert left.index("current") == 1 and desk.snapshot is before
    choices.event_generate("<Return>")
    flush()
    assert desk.presentation.active == ids[1] and 1 in visible()
    left.focus_force()
    left.event_generate("<Left>")
    flush()
    assert desk.presentation.active == ids[0]
    left.event_generate("<Left>")
    flush()
    assert desk.presentation.active == ids[13] and 13 in visible()
    def scroll(sequence, delta):
        x = next(x for x in range(left.winfo_width()) if left.identify(x, 10))
        left.event_generate(sequence, delta=delta, x=x, y=10)
        flush()

    for i in range(12, -1, -1):
        scroll("<Shift-MouseWheel>", 120)
        assert desk.presentation.active == ids[i] and left.index("current") == i and i in visible()
    for i in range(1, 14):
        scroll("<MouseWheel>", -120)
        assert desk.presentation.active == ids[i] and left.index("current") == i and i in visible()
    if left.tk.call("info", "commands", "tk::PreciseScrollDeltas"):
        scroll("<TouchpadScroll>", -(18 << 16))
        assert desk.presentation.active == ids[13]
        scroll("<TouchpadScroll>", -(18 << 16))
        assert desk.presentation.active == ids[12]
        scroll("<TouchpadScroll>", 36)
        assert desk.presentation.active == ids[13]
    # Windows defaults to a screen-sized maximum even for programmatic resizes.
    window.maxsize(3600, window.maxsize()[1])
    window.geometry("3600x400")
    flush()
    assert len(visible()) == 14 and left.index("current") == 13
finally:
    root.close()
''',
    "chooser-location": '''
desk = Workbench(("left", "right"), bind, allow_detach=True, on_closed=on_closed, show_tab_chooser=True)
show()
try:
    open_inspector("First")
    second = open_inspector("Current")
    window.geometry("600x400+-910+-475")
    flush()
    button, = (child for child in left.master.winfo_children() if isinstance(child, ttk.Button))
    window.focus_force()
    flush()
    def click():
        for event in ("<Enter>", "<ButtonPress-1>", "<ButtonRelease-1>"):
            button.event_generate(event, x=8, y=8)
            flush()
    click()
    popup, choices = visible_chooser()
    click()
    assert not popup.winfo_ismapped()
    click()
    window.geometry("500x400")
    flush()
    assert not popup.winfo_ismapped()
    click()
    assert choices.focus_get() is choices
    assert abs(popup.winfo_rootx() - button.winfo_rootx()) <= 2
    assert abs(popup.winfo_rooty() - button.winfo_rooty() - button.winfo_height()) <= 2
    assert choices.size() == 2 and "First" in choices.get(0)
    choices.event_generate("<ButtonPress-1>", x=8, y=6)
    choices.event_generate("<ButtonRelease-1>", x=8, y=6)
    flush()
    assert not popup.winfo_ismapped() and desk.presentation.active != second
finally:
    root.close()
''',
    "splitter": '''
show()
try:
    open_inspector()
    open_inspector("Other", region="right")
    flush()
    grip, = (child for child in left.master.master.winfo_children() if child.winfo_class() == "MagicTabsSplitter")
    old = left.master.winfo_width()
    before = desk.snapshot
    x = grip.winfo_rootx() + 2
    def send(kind, delta):
        grip.event_generate(kind, x=x + delta - grip.winfo_rootx(), y=25)
        flush()
    send("<ButtonPress-1>", 0)
    send("<B1-Motion>", 72)
    assert left.master.winfo_width() == old + 72 and desk.snapshot is before
    send("<ButtonRelease-1>", 72)
    assert left.master.winfo_width() == old + 72 and desk.snapshot.tabs == before.tabs
    assert desk.snapshot.revision == before.revision + 1
finally:
    root.close()
''',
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
    raise AssertionError((index, notebook.tabs(), notebook.winfo_geometry()))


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

    assert not any(str(v.cget("text")).startswith("Tabs") for v in descendants(window, ttk.Button))
    editor = ttk.Entry(page(left))
    editor.place(x=0, y=0)
    editor.focus_force()
    flush()
    editor.event_generate("<Control-KeyPress-Tab>")
    flush()
    assert desk.snapshot.active == second and context(page(left)) == "second"
    edit(page(left)).focus_force()
    flush()
    edit(page(left)).event_generate("<Control-Shift-KeyPress-Tab>")
    flush()
    assert desk.snapshot.active == first and context(page(left)) == "first"
    editor.destroy()
    window.focus_force()
    flush()
    window.event_generate("<Control-KeyPress-Tab>")
    flush()
    assert desk.snapshot.active == second
    window.event_generate("<Control-Shift-KeyPress-Tab>")
    flush()
    assert desk.snapshot.active == first
    left.focus_force()
    flush()
    left.event_generate("<Control-KeyPress-Tab>")
    flush()
    assert desk.snapshot.active == second and context(page(left)) == "second"

    before = desk.snapshot
    x, y = hit(left, 1)
    left.event_generate("<MouseWheel>", delta=120, x=x, y=y)
    flush()
    assert desk.snapshot.active == first and left.index("current") == 0
    assert desk.snapshot.revision == before.revision + 1
    left.event_generate("<MouseWheel>", delta=120, x=x, y=y)
    flush()
    assert desk.snapshot.revision == before.revision + 1
    received = []
    page(left).bind("<MouseWheel>", lambda event: received.append(event.delta))
    page(left).event_generate("<MouseWheel>", x=5, y=5, delta=-120)
    flush()
    assert received == [-120] and desk.snapshot.active == first

    desk.select(first)
    before = desk.snapshot
    flush()
    assert desk.snapshot is before and context(page(left)) == "first"

    desk.move(first, region="left")
    before = desk.snapshot
    flush()
    assert desk.snapshot is before and context(page(left)) == "first"
    assert before.regions[0].tabs[0].id == second

    # Keep all three native tabs visible for the stale-click test. At the
    # default width the third tab can scroll tab zero out of the hit area.
    window.geometry("1200x450")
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
    "docking": '''
desk = Workbench(("left", "right"), bind, allow_detach=True, on_closed=on_closed, show_tab_chooser=True, responsive=(
    LayoutVariant("wide", PaneGroup(("left", "right")), "right", min_width=560),
    LayoutVariant("narrow", "single", "single"),
))
show()
try:
    window.geometry("680x400")
    inspector = open_inspector("edited", "left")
    resident = open_inspector("resident", "right")
    flush()
    edit(page(left)).invoke()
    flush()

    def tab_at(notebook):
        for y in range(35):
            for x in range(3, notebook.winfo_width(), 3):
                if notebook.identify(x, y) and notebook.tk.call(str(notebook), "index", f"@{x},{y}") == 0:
                    return notebook.winfo_rootx() + x, notebook.winfo_rooty() + y
        raise AssertionError("missing tab hit target")

    def send(sequence, point, notebook=None):
        source_notebook = left if notebook is None else notebook
        x, y = point
        source_notebook.event_generate(sequence, x=x-source_notebook.winfo_rootx(),
                                       y=y-source_notebook.winfo_rooty(), rootx=x, rooty=y)

    source = tab_at(left)
    slot = tab_at(right)
    before = desk.snapshot

    def covered_drop(source_widget, start, target, when):
        surface = right.master.master
        cover = ttk.Button(surface, text="Foreground")
        x, y = target

        def cover_target():
            cover.place(x=x - surface.winfo_rootx() - 2, y=y - surface.winfo_rooty() - 2, width=30, height=30)
            cover.lift()
            flush()
            assert surface.winfo_containing(x, y) is cover

        try:
            if when == "hover":
                cover_target()
            send("<ButtonPress-1>", start, source_widget)
            send("<B1-Motion>", target, source_widget)
            flush()
            outlines = [widget for widget in surface.winfo_children() if isinstance(widget, tk.Frame)
                        and widget.cget("background") == "#4385e0" and widget.winfo_ismapped()]
            assert bool(outlines) == (when == "painted")
            if when == "painted":
                cover_target()
            send("<ButtonRelease-1>", target, source_widget)
            flush()
        finally:
            cover.destroy()

    for when in ("hover", "painted"):
        covered_drop(left, source, slot, when)
        assert desk.snapshot is before
    send("<ButtonPress-1>", source)
    send("<B1-Motion>", slot)
    send("<ButtonRelease-1>", slot)
    flush()
    assert desk.snapshot is before

    left.focus_force()
    flush()
    send("<ButtonPress-1>", source)
    send("<B1-Motion>", slot)
    flush()
    surface = right.master.master
    outside = window.winfo_rootx() + window.winfo_width() + 70, window.winfo_rooty() + 150
    send("<B1-Motion>", outside)
    flush()
    badge, = (w for w in surface.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable())
    assert "Inspector" in badge.winfo_children()[0].cget("text")
    assert abs(badge.winfo_rooty() + badge.winfo_height() // 2 - outside[1]) <= 32
    assert min(abs(badge.winfo_rootx() + dx - outside[0]) for dx in (0, badge.winfo_width())) <= 16
    centre = (right.master.winfo_rootx() + right.master.winfo_width() // 2,
              right.master.winfo_rooty() + right.master.winfo_height() // 2)
    send("<B1-Motion>", centre)
    flush()
    guides = [w for w in surface.winfo_children() if isinstance(w, tk.Label) and w.winfo_viewable()]
    assert len(guides) == 5
    assert any("Join" in w.cget("text") for w in guides)
    below = next(w for w in guides if "Below" in w.cget("text"))
    send("<B1-Motion>", (below.winfo_rootx() + 8, below.winfo_rooty() + 8))
    flush()
    # Our own divider must not strike through the middle row of target names.
    assert surface.winfo_containing(*centre) in guides
    left.event_generate("<Escape>")
    send("<ButtonRelease-1>", slot)
    flush()
    assert all(not w.winfo_exists() or not w.winfo_viewable() for w in guides)
    assert not badge.winfo_exists() or not badge.winfo_viewable()
    assert desk.snapshot is before

    send("<ButtonPress-1>", source)
    send("<B1-Motion>", slot)
    flush()
    assert desk.snapshot is before
    send("<ButtonRelease-1>", slot)
    flush()
    assert not left.tabs() and len(right.tabs()) == 2
    assert tuple(tab.id for tab in desk.presentation.regions[1].tabs) == (inspector, resident)
    assert edit(page(right)).cget("text") == "Edits: 1"
    assert events.count(("bind", inspector)) == 1

    empty = left.master
    target = empty.winfo_rootx() + empty.winfo_width() // 2, empty.winfo_rooty() + empty.winfo_height() // 2
    before = desk.snapshot
    cover = tk.Frame(empty.master, background="red")
    try:
        send("<ButtonPress-1>", tab_at(right), right)
        send("<B1-Motion>", target, right)
        flush()
        cover.place(x=empty.winfo_x() + 6, y=empty.winfo_y() + 1, width=1, height=1)
        cover.lift()
        flush()
        send("<ButtonRelease-1>", target, right)
        flush()
        assert desk.snapshot is before
    finally:
        cover.destroy()
    send("<ButtonPress-1>", tab_at(right), right)
    send("<B1-Motion>", target, right)
    flush()
    send("<ButtonRelease-1>", target, right)
    flush()
    assert desk.presentation.docking_layout == before.docking_layout
    assert desk.presentation.regions[0].tabs[0].id == inspector
    desk.move(inspector, region="right", before=resident)
    flush()

    old = right.master
    original = old.winfo_x(), old.winfo_y(), old.winfo_width(), old.winfo_height()
    edge = old.winfo_rootx() + old.winfo_width() - 3, old.winfo_rooty() + old.winfo_height() // 2
    before = desk.snapshot
    for when in ("hover", "painted"):
        covered_drop(right, tab_at(right), edge, when)
        assert desk.snapshot is before
    surface = old.master
    cover = tk.Frame(surface, background="red")
    try:
        for when in ("before-exposure", "painted"):
            send("<ButtonPress-1>", tab_at(right), right)
            send("<B1-Motion>", edge, right)
            if when == "painted":
                flush()
            divider = original[0] + (original[2] - 4) // 2
            cover.place(x=divider + 1, y=original[1] + 8, width=1, height=1)
            cover.lift()
            flush()
            point = surface.winfo_rootx() + divider + 1, surface.winfo_rooty() + original[1] + 8
            assert surface.winfo_containing(*point) is cover
            # Depending on the theme's border width the page can fill this edge.
            hit = surface.winfo_containing(*edge)
            while hit is not None and hit is not right:
                hit = hit.master
            assert hit is right
            send("<ButtonRelease-1>", edge, right)
            flush()
            assert desk.snapshot is before
            cover.place_forget()
    finally:
        cover.destroy()
    send("<ButtonPress-1>", tab_at(right), right)
    send("<B1-Motion>", edge, right)
    flush()
    send("<ButtonRelease-1>", edge, right)
    flush()
    split = next(region.id for region in desk.presentation.regions if region.id not in ("left", "right"))
    moved = next(notebook for notebook in descendants(window, ttk.Notebook) if notebook.tabs() and context(page(notebook)) == "edited")
    x, y, width, height = original
    first = (width - 4) // 2
    assert (old.winfo_x(), old.winfo_y(), old.winfo_width(), old.winfo_height()) == (x, y, first, height)
    assert (moved.master.winfo_x(), moved.master.winfo_y(), moved.master.winfo_width(), moved.master.winfo_height()) == (
        x + first + 4, y, width - first - 4, height,
    )

    assert isinstance(desk.detach(inspector), Applied)
    flush()
    host = floating()
    assert edit(host).cget("text") == "Edits: 1"
    host.tk.call(host.protocol("WM_DELETE_WINDOW"))
    flush()
    before = desk.snapshot
    window.geometry("390x400")
    flush()
    single, = descendants(window, ttk.Notebook)
    assert desk.snapshot is before and len(single.tabs()) == 2
    chooser, = (widget for widget in single.master.winfo_children() if isinstance(widget, ttk.Button))
    chooser.invoke()
    flush()
    popup, choices = visible_chooser()
    assert "resident" in choices.get(0)
    choices.selection_clear(0, "end")
    choices.selection_set(0)
    choices.event_generate("<<ListboxSelect>>")
    flush()
    assert desk.presentation.active == inspector and context(page(single)) == "resident"
    choices.event_generate("<Leave>")
    flush()
    assert popup.winfo_ismapped() and desk.presentation.active == inspector and context(page(single)) == "edited"
    choices.event_generate("<<ListboxSelect>>")
    flush()
    assert context(page(single)) == "resident"
    choices.focus_force()
    choices.event_generate("<Escape>")
    flush()
    assert not popup.winfo_ismapped() and chooser.focus_get() is chooser
    assert desk.presentation.active == inspector and context(page(single)) == "edited"
    chooser.invoke()
    flush()
    choices.focus_force()
    choices.event_generate("<Up>")
    flush()
    assert context(page(single)) == "resident" and desk.presentation.active == inspector
    choices.event_generate("<Return>")
    flush()
    assert desk.presentation.active == resident and single.focus_get() is single
    chooser.invoke()
    flush()
    choices.focus_force()
    edit(page(single)).focus_force()
    flush()
    assert not popup.winfo_ismapped() and single.focus_get() is edit(page(single))
    window.geometry("680x400")
    flush()
    assert tuple(region.id for region in desk.presentation.regions) == ("left", "right", split)
    restored = next(notebook for notebook in descendants(window, ttk.Notebook)
                    if notebook.tabs() and context(page(notebook)) == "edited")
    assert edit(page(restored)).cget("text") == "Edits: 1"
    desk.close(inspector)
    flush()
    assert events.count(("release", inspector)) == 1
finally:
    root.close()
''',
    "subscriber-failure": '''
show()
try:
    inspector = open_inspector()
    flush()
    observed = []

    def fail():
        raise RuntimeError("broken committed observer")

    stop = desk._ref().subscribe(fail)
    desk._ref().subscribe(lambda: observed.append(desk.snapshot.tabs))
    assert isinstance(desk.close(inspector), Applied)
    flush()
    assert observed == [()] and not left.tabs()
    assert [entry for entry in events if entry[1] == inspector] == [
        ("bind", inspector), ("mount", inspector), ("unmount", inspector), ("release", inspector), ("closed", inspector),
    ]
    stop()
finally:
    root.close()
''',
    "rejected-resize": '''
def resize_and_fail(request):
    if request.descriptor == "rejected":
        window.geometry("390x400")
        flush()
        assert tuple(region.id for region in desk.presentation.regions) == ("left", "right")
        raise ValueError("rejected bind")
    return bind(request)

desk = Workbench(("left", "right"), resize_and_fail, responsive=(
    LayoutVariant("wide", PaneGroup(("left", "right")), "right", min_width=560),
    LayoutVariant("narrow", "single", "single"),
))
show()
try:
    window.geometry("680x400")
    inspector = open_inspector()
    flush()
    before = desk.snapshot
    result = desk.open("rejected", region="right")
    assert isinstance(result, Rejected) and result.reason == "rejected bind"
    flush()
    assert desk.snapshot is before
    assert desk.presentation.docking_layout == "single" and desk.presentation.active == inspector
    notebook, = descendants(window, ttk.Notebook)
    assert context(page(notebook)) == "Loan 842"
finally:
    root.close()
''',
    "clipped-native": '''
from pyrolyze_tk.extensions._tab_docking import TkDocking
from pyrolyze.magic_tabs.drag import DockDrag

host = tk.Tk()
host.geometry("600x300")
if host.tk.call("tk", "windowingsystem") == "win32":
    host.attributes("-topmost", True)
try:
    for populated in (False, True):
        desk = Workbench(("left", "right"), bind)
        moving = desk.open("moving", region="left").tab_id
        right_ids = [desk.open(f"right {i}", region="right").tab_id for i in range(180 if populated else 1)]

        clip = tk.Frame(host)
        clip.place(x=0, y=0, width=350 if not populated else 500, height=250)
        surface = tk.Frame(clip)
        surface.place(x=0, y=0, width=500 if not populated else 300, height=250)
        adapter = TkDocking(desk)
        adapter.mount(surface)
        notebooks = {}
        for region, ids in (("left", [moving]), ("right", right_ids)):
            holder = tk.Frame(surface)
            notebook = ttk.Notebook(holder)
            attached = {}
            for tab_id in ids:
                tab = ttk.Frame(notebook)
                notebook.add(tab, text="A long notebook tab")
                attached[str(tab)] = tab_id
            adapter.attach(region, notebook, attached)
            notebooks[region] = notebook
        host.update()
        area = notebooks["right"].master
        bounds = (area.winfo_rootx(), area.winfo_rooty(), area.winfo_width(), area.winfo_height())
        x, y, width, height = bounds
        target = ((x + width - 4 if populated else x + 4), y + height // 2)
        drag = DockDrag(desk, "left", moving)
        if populated:
            measured = adapter._measure("right", adapter._panes["right"], bounds)
            assert 0 < len(measured.tabs) < len(right_ids)
        else:
            assert adapter._resolve(drag, target) is None, "the split divider is clipped by the native parent"
            clip.place_configure(width=500)
            host.update()
        cue = adapter._resolve(drag, target)
        assert cue is not None and cue.edge == ("right" if populated else "left")
        adapter._show(cue)
        host.update()
        assert adapter._painted == cue
        if not populated:
            before = desk.snapshot
            clip.place_configure(width=350)
            host.update()
            assert adapter._resolve(drag, target) is None
            assert drag.release(adapter._painted, adapter._resolve(drag, target)) is None
            assert desk.snapshot is before
            clip.place_configure(width=500)
            host.update()
            drag = DockDrag(desk, "left", moving)
            cue = adapter._resolve(drag, target)
            adapter._show(cue)
            host.update()
            assert adapter._painted == cue
        assert isinstance(drag.release(adapter._painted, adapter._resolve(drag, target)), Applied)
        assert len(desk.presentation.regions) == 3
        adapter.unmount(surface)
        desk.dispose()
        clip.destroy()
finally:
    host.destroy()
''',
    "clipped-insertion": '''
from pyrolyze_tk.extensions._tab_docking import TkDocking
from pyrolyze.magic_tabs.drag import DockDrag

host = tk.Tk()
host.geometry("600x350")
if host.tk.call("tk", "windowingsystem") == "win32":
    host.attributes("-topmost", True)
try:
    desk = Workbench(("top", "bottom"), bind, layout=PaneGroup(("top", "bottom"), vertical=True))
    moving = desk.open("moving", region="top").tab_id
    resident = desk.open("resident", region="bottom").tab_id
    clip = tk.Frame(host)
    clip.place(x=0, y=0, width=500, height=300)
    surface = tk.Frame(clip)
    surface.place(x=0, y=0, width=450, height=300)
    adapter = TkDocking(desk)
    adapter.mount(surface)
    for region, tab_id in (("top", moving), ("bottom", resident)):
        holder = tk.Frame(surface)
        notebook = ttk.Notebook(holder)
        tab = ttk.Frame(notebook)
        notebook.add(tab, text="An especially long resident tab with a distinguishable label")
        adapter.attach(region, notebook, {str(tab): tab_id})
    host.update()
    pane = adapter._panes["bottom"]
    holder = pane.notebook.master
    bounds = (holder.winfo_rootx(), holder.winfo_rooty(), holder.winfo_width(), holder.winfo_height())
    measured = adapter._measure("bottom", pane, bounds)
    x, y, width, height = measured.tabs[0].bounds
    target = (x + width // 4, y + height // 2)
    drag = DockDrag(desk, "top", moving)
    cue = adapter._resolve(drag, target)
    assert cue is not None and cue.before == resident
    adapter._show(cue)
    host.update()
    assert adapter._painted == cue
    marker_point = (cue.marker[0] + 1, cue.marker[1] + 1)
    assert host.winfo_containing(*marker_point) in adapter._markers
    assert adapter._resolve(drag, marker_point) == cue

    # Keep the pointer over the tab while its insertion line falls outside the visible ancestor.
    clip_offset = target[0] - host.winfo_rootx() - 2
    clip.place_configure(x=clip_offset, width=60)
    surface.place_configure(x=-clip_offset)
    host.update()
    assert host.winfo_containing(*target) is pane.notebook
    assert host.winfo_containing(*marker_point) not in adapter._markers
    before = desk.snapshot
    assert adapter._resolve(drag, target) is None
    assert drag.release(adapter._painted, adapter._resolve(drag, target)) is None
    assert desk.snapshot is before
    adapter.cancel()
    adapter._show(cue)
    host.update()
    assert adapter._painted is None
    clip.place_configure(x=0, width=500)
    surface.place_configure(x=0)
    host.update()
    drag = DockDrag(desk, "top", moving)
    cue = adapter._resolve(drag, target)
    assert cue is not None and cue.before == resident
    adapter.cancel()
    adapter._show(cue)
    host.update()
    assert isinstance(drag.release(adapter._painted, adapter._resolve(drag, target)), Applied)
    adapter.unmount(surface)
    desk.dispose()
finally:
    host.destroy()
''',
}
