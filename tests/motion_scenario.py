#@pyrolyze
import tkinter as tk
from tkinter import ttk
from time import perf_counter, sleep

from pyrolyze.api import app_context_override, keyed, mount, pyrolyze, use_state
from pyrolyze.motion import (
    MOTION_POLICY, BackgroundMotion, ButtonMotion, Curve, LayoutMotion, Mode, Motion, MotionPolicy,
)
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk
from pyrolyze_tk.native_host import mount_root
from pyrolyze_tk import motion


def expose(change):
    global update
    update = change


def remember(k, button):
    buttons[k] = button


@pyrolyze
def row(k):
    Tk.CButton(text=str(k), width=12, height=2, on_mount=lambda b: remember(k, b),
               on_command=lambda: actions.append(k))


@pyrolyze
def rows(order, grid):
    with Tk.CFrame():
        if grid:
            for k in keyed(order, key=lambda n: n):
                with mount(Tk.mounts.grid(row=order.index(k)//2, column=order.index(k)%2,
                                          sticky="nsew", padx=3, pady=2)):
                    row(k)
        else:
            for k in keyed(order, key=lambda n: n):
                with mount(Tk.mounts.pack(fill="x", pady=3)):
                    row(k)


@pyrolyze
def app(grid):
    state, change = use_state(((0, 1, 2, 3), Mode.NORMAL, "white"))
    order, mode, colour = state
    expose(change)
    with app_context_override[MOTION_POLICY](MotionPolicy(mode=mode)):
        with app_context_override[MOTION_POLICY](MotionPolicy(
            layout=LayoutMotion(Curve.SPRING if grid else Curve.EASE, 540), button=ButtonMotion()
        )):
            with Tk.CTtkFrame(motion=Motion.OFF):
                with mount(Tk.mounts.pack(fill="x")):
                    Tk.CLabel(text="Colour", bg=colour, motion=BackgroundMotion(420))
                    Tk.CTtkButton(text="Test", motion=Motion.DEFAULT)
                with mount(Tk.mounts.pack(fill="both", expand=True)):
                    rows(order, grid)


buttons = {}
actions = []


def wait(window, ms):
    end = perf_counter() + ms / 1000
    while perf_counter() < end:
        window.update()
        sleep(.003)
    window.update()


def run(grid):
    actions.clear()
    root = mount_root(app, grid)
    window = root.host.root
    errors = []
    window.report_callback_exception = lambda _, exc, tb: errors.append(exc)
    try:
        window.geometry("420x360")
        if window.tk.call("tk", "windowingsystem") == "win32":
            window.attributes("-topmost", True)
        root.host.show()
        wait(window, 110)
        a = buttons[0]
        panel = a.master
        ink, themed = root.widget.winfo_children()[:2]
        assert isinstance(themed, ttk.Button)
        assert a.winfo_ismapped()
        a.focus_force()
        initial = motion.bounds(a)
        update(((3, 2, 1, 0), Mode.NORMAL, "black"))
        wait(window, 85)
        mid = motion.bounds(a)
        assert mid[1] > initial[1], (mid, initial)
        assert a is buttons[0] and window.focus_get() == a, (a, buttons[0], window.focus_get())
        assert window.winfo_containing(a.winfo_rootx()+5, a.winfo_rooty()+5) is a
        assert 0 < ink.winfo_rgb(ink.cget("bg"))[0] < 65535
        a.event_generate("<ButtonPress-1>", x=5, y=5)
        assert motion.state(a).amount > .2
        a.event_generate("<ButtonRelease-1>", x=5, y=5)
        update(((0, 1, 2, 3), Mode.NORMAL, "white"))
        wait(window, 40)
        assert a.winfo_y() > initial[1]
        wait(window, 600)
        assert motion.bounds(a) == initial
        assert motion.state(a).amount < .2
        themed.event_generate("<Enter>")
        wait(window, 55)
        assert 0 < motion.state(themed).amount < .18
        themed.event_generate("<Leave>")
        wait(window, 130)
        assert motion.state(themed).amount == 0
        update(((3, 2, 1, 0), Mode.NORMAL, "black"))
        wait(window, 75)
        update(((3, 2, 1, 0), Mode.REDUCED, "black"))
        wait(window, 45)
        layout = motion.state(panel).layout
        assert motion.bounds(a) == motion.bounds(layout.slots[a])
        assert not layout.moves
        assert ink.winfo_rgb(ink.cget("bg"))[0] > 0
        update(((3, 2, 1, 0), Mode.INSTANT, "black"))
        wait(window, 45)
        assert ink.winfo_rgb(ink.cget("bg"))[0] == 0
        update(((3, 2, 1), Mode.NORMAL, "white"))
        wait(window, 65)
        assert not a.winfo_exists()
        update(((0, 3, 2, 1), Mode.NORMAL, "black"))
        wait(window, 75)
        fresh = buttons[0]
        assert fresh is not a and fresh.winfo_y() > initial[1]
        wait(window, 580)
        assert motion.bounds(fresh) == initial
        fresh.invoke()
        assert actions[-1] == 0
        if grid:
            panel.columnconfigure(0, weight=1)
        window.geometry("620x390")
        wait(window, 85)
        assert initial[2] < fresh.winfo_width() < layout.slots[fresh].winfo_width()
        motion.reduced_motion = lambda: True
        wait(window, 55)
        assert motion.bounds(fresh) == motion.bounds(layout.slots[fresh])
        motion.reduced_motion = lambda: False
        sources = motion.state(panel).binding.sources
        update(((1, 3, 2, 0), Mode.NORMAL, "white"))
        wait(window, 50)
        assert not errors, errors
    finally:
        root.close()
    assert not any(source.has_subscribers() for source in sources)
    assert not errors, errors


@pyrolyze
def switching():
    state, change = use_state((Motion.OFF, False, "red"))
    expose(change)
    recipe, reverse, colour = state
    with Tk.CFrame(motion=recipe):
        for k in keyed((1, 0) if reverse else (0, 1), key=lambda n: n):
            with mount(Tk.mounts.pack(fill="x")):
                Tk.CButton(text=str(k), fg=colour, motion=Motion.DEFAULT,
                           on_mount=lambda b, n=k: remember(n, b))


def opt_in():
    root = mount_root(switching)
    window = root.host.root
    root.host.show()
    try:
        wait(window, 100)
        button = buttons[0]
        assert button.winfo_manager() == "pack"
        button.event_generate("<Enter>")
        wait(window, 50)
        button.event_generate("<Leave>")
        wait(window, 130)
        assert button.cget("foreground") == "red", button.cget("foreground")
        recipe = LayoutMotion(duration_ms=530)
        update((recipe, False, "green"))
        wait(window, 70)
        assert motion.state(root.widget).layout.slots[button].winfo_ismapped()
        update((recipe, True, "green"))
        wait(window, 85)
        assert 0 < button.winfo_y() < button.winfo_height()
        update((Motion.OFF, True, "green"))
        wait(window, 45)
        assert button.winfo_y() == button.winfo_height()
        button.event_generate("<Enter>")
        wait(window, 45)
        button.event_generate("<Leave>")
        wait(window, 130)
        assert button.cget("foreground") == "green"
    finally:
        root.close()


def exercise():
    motion.reduced_motion = lambda: False
    run(False)
    run(True)
    opt_in()
