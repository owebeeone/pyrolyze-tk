"""Tk presentation clocks. Native geometry managers own the destination slots."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
import sys
from time import perf_counter
import tkinter as tk
from tkinter import ttk
from typing import Any

from pyrolyze.api import MISSING
from pyrolyze.backends.model import MountState
from pyrolyze.motion import (
    BackgroundMotion, ButtonMotion, LayoutMotion, Mode, Motion, MotionPolicy, _Binding,
)

Rect = tuple[int, int, int, int]
States = Mapping[tuple[object, ...], MountState]
Frames = (tk.Frame, tk.LabelFrame, ttk.Frame, ttk.LabelFrame)
Buttons = (tk.Button, tk.Checkbutton, tk.Radiobutton, tk.Menubutton,
           ttk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Menubutton)


def reduced_motion() -> bool:
    if sys.platform == "win32":
        import ctypes
        enabled = ctypes.c_int()
        if ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0):
            return not enabled.value
    return False


def state(widget: object) -> Controller | None:
    return getattr(widget, "_pyrolyze_motion", None)


def bounds(widget: tk.Misc) -> Rect:
    return widget.winfo_x(), widget.winfo_y(), widget.winfo_width(), widget.winfo_height()


@dataclass(slots=True)
class Move:
    start: Rect
    end: Rect
    speed: tuple[float, ...] = (0., 0., 0., 0.)
    velocity: tuple[float, ...] = (0., 0., 0., 0.)

    def sample(self, recipe: LayoutMotion, elapsed: float) -> Rect:
        values = [recipe.curve.sample(a, b, v, elapsed, recipe.seconds)
                  for a, b, v in zip(self.start, self.end, self.speed)]
        self.velocity = tuple(v for _, v in values)
        x, y, w, h = (round(x) for x, _ in values)
        return x, y, max(1, w), max(1, h)


class Layout:
    def __init__(self, owner: Controller):
        self.owner = owner
        self.parent = owner.widget
        self.slots: dict[tk.Widget, tk.Frame] = {}
        self.moves: dict[tk.Widget, Move] = {}
        self.targets: dict[tk.Widget, Rect] = {}
        self.pending: str | None = None
        self.parent.bind("<Map>", self.request, add=True)

        # A live opt-in can occur with a clean child list. Transfer the native
        # constraints in their original order without waiting for another render.
        for child in self.parent.pack_slaves():
            self.targets[child] = bounds(child)
            self.slot(child).pack(**child.pack_info(), before=child)
            self.place(child, self.targets[child])
        for child in reversed(self.parent.grid_slaves()):
            self.targets[child] = bounds(child)
            self.slot(child).grid(**child.grid_info())
            self.place(child, self.targets[child])

    def slot(self, child: tk.Widget) -> tk.Frame:
        if child not in self.slots:
            frame = tk.Frame(self.parent, takefocus=False, borderwidth=0, highlightthickness=0,
                             width=child.winfo_reqwidth(), height=child.winfo_reqheight())
            frame.bind("<Configure>", self.request)
            frame.bind("<Map>", self.request)
            frame.lower()
            self.slots[child] = frame
            child._motion_parent = self
        return self.slots[child]

    def proxy(self, states: States) -> dict[tuple[object, ...], MountState]:
        return {
            key: replace(s, objects=tuple(replace(r, value=self.slot(r.value)) for r in s.objects))
            if s.mount_point.name in ("pack", "grid") else s for key, s in states.items()
        }

    def prune(self, states: States) -> None:
        wanted = {r.value for s in states.values() if s.mount_point.name in ("pack", "grid") for r in s.objects}
        for child in self.slots.keys() - wanted:
            self.slots.pop(child).destroy()
            self.moves.pop(child, None)
            self.targets.pop(child, None)
            if getattr(child, "_motion_parent", None) is self:
                child._motion_parent = None
                if child.winfo_exists() and child.winfo_manager() == "place":
                    child.place_forget()
        self.request()

    def request(self, event: tk.Event | None = None) -> None:
        if not self.owner.closed and self.pending is None:
            self.pending = self.parent.after_idle(self.sync)

    def sync(self) -> None:
        self.pending = None
        if self.owner.closed:
            return
        # Re-read requested sizes after font, text or nested layout changes.
        resized = False
        for child, slot in self.slots.items():
            if child.winfo_exists():
                w, h = child.winfo_reqwidth(), child.winfo_reqheight()
                if (w, h) != (slot.winfo_reqwidth(), slot.winfo_reqheight()):
                    slot.configure(width=w, height=h)
                    resized = True
        outer = getattr(self.parent, "_motion_parent", None)
        if outer:
            outer.request()
        if resized:
            self.request()
            return
        if not self.parent.winfo_ismapped():
            return
        targets = {w: bounds(s) for w, s in self.slots.items()
                   if s.winfo_ismapped() and w.winfo_exists()}
        if targets != self.targets:
            self.retarget(targets)

    def place(self, widget: tk.Widget, rect: Rect) -> None:
        x, y, width, height = rect
        widget.place(in_=self.parent, bordermode="outside", x=x, y=y, width=width, height=height)

    def retarget(self, targets: dict[tk.Widget, Rect]) -> None:
        old, self.moves = self.moves, {}
        recipe = self.owner.recipe
        for widget, end in targets.items():
            start = bounds(widget)
            if widget not in self.targets:
                x, y, w, h = end
                start = (x, y + min(16, h), w, h) if self.targets else end
            if recipe and start != end and not self.owner.system_reduced():
                move = Move(start, end)
                if widget in old:
                    move.speed = old[widget].velocity
                self.moves[widget] = move
                self.place(widget, start)
            else:
                self.place(widget, end)
        self.targets = targets
        if self.moves:
            focus = self.parent.focus_get()
            if focus in self.moves:
                focus.tk.call("raise", focus._w)
            self.started = perf_counter()
            self.owner.schedule()

    def tick(self, now: float) -> None:
        recipe = self.owner.recipe
        elapsed = now - self.started
        done = not recipe or self.owner.system_reduced() or elapsed >= recipe.seconds
        for child, move in self.moves.items():
            if child.winfo_exists() and getattr(child, "_motion_parent", None) is self:
                self.place(child, move.end if done else move.sample(recipe, elapsed))
        if done:
            self.moves.clear()

    def close(self) -> None:
        if self.pending:
            self.parent.after_cancel(self.pending)
        self.moves.clear()
        self.targets.clear()
        self.slots.clear()


def blend(widget: tk.Widget, a: str, b: str, t: float) -> str:
    start, end = widget.winfo_rgb(a), widget.winfo_rgb(b)
    return "#" + "".join(f"{round((x+(y-x)*t)/257):02x}" for x, y in zip(start, end))


class Controller:
    def __init__(self, widget: tk.Widget, policy: MotionPolicy):
        self.widget, self.policy = widget, policy
        self.binding = _Binding(MISSING)
        self.unsubscribe: list[Callable[[], None]] = []
        self.closed = False
        self.recipe: LayoutMotion | None = None
        self.button: ButtonMotion | None = None
        self.background: BackgroundMotion | None = None
        self.layout: Layout | None = None
        self.strip = None
        self.clock: str | None = None
        self.fade: tuple[str, str, float] | None = None
        self.pulse: tuple[float, float, float] | None = None
        self.amount = 0.
        self.hover = False
        self.mode = Mode.NORMAL
        self.follow_system = True
        widget._pyrolyze_motion = self
        widget.bind("<Destroy>", lambda event: self.close(), add=True)
        if isinstance(widget, Buttons):
            for sequence in ("<Enter>", "<Leave>", "<ButtonPress-1>", "<ButtonRelease-1>",
                             "<KeyPress-space>", "<KeyRelease-space>", "<FocusOut>", "<Unmap>"):
                widget.bind(sequence, self.input, add=True)
            if isinstance(widget, ttk.Widget):
                self.style = ttk.Style(widget)
                self.original = str(widget.cget("style")) or widget.winfo_class()
                self.highlight = f"Motion{id(self)}.{self.original}"
            else:
                self.original = widget.cget("foreground")

    def bind(self, value: object) -> None:
        self.disconnect()
        self.binding = value if isinstance(value, _Binding) else _Binding(value)
        self.refresh()
        for source in self.binding.sources:
            self.unsubscribe.append(source.subscribe_priority(self.refresh))

    def system_reduced(self) -> bool:
        return self.follow_system and reduced_motion()

    def refresh(self, _: object = None) -> None:
        if self.closed:
            return
        policy = self.binding.policy(self.policy)
        self.mode = policy.mode
        old_follow = self.follow_system
        self.follow_system = policy.follow_system
        local = self.binding.local
        widget = self.widget
        if isinstance(widget, (*Frames, ttk.Notebook)):
            old = self.recipe
            recipe = policy.resolve(LayoutMotion, MISSING if isinstance(local, BackgroundMotion) else local)
            self.recipe = recipe if self.mode.spatial else None
            if isinstance(widget, Frames):
                if self.layout is None and local != Motion.OFF and (recipe or self.binding.sources):
                    self.layout = Layout(self)
                if self.layout and (old != self.recipe or old_follow != self.follow_system) and self.layout.moves:
                    self.layout.retarget(self.layout.targets)
            elif self.strip and (old != self.recipe or old_follow != self.follow_system):
                self.strip.refresh()
            if isinstance(local, LayoutMotion) or local == Motion.DEFAULT:
                local = MISSING
        if isinstance(widget, Buttons):
            previous = self.button
            self.button = policy.resolve(ButtonMotion, MISSING if isinstance(local, BackgroundMotion) else local)
            if isinstance(local, ButtonMotion) or local == Motion.DEFAULT:
                local = MISSING
            if not self.button or not self.mode.effects:
                self.pulse = None
                self.paint(.14 if self.button and self.hover else 0.)
            elif previous != self.button and self.pulse:
                self.pulse = self.amount, self.pulse[1], perf_counter()
        previous_bg = self.background
        self.background = policy.resolve(BackgroundMotion, local)
        if self.fade:
            if not self.background or not self.mode.effects:
                widget.configure(background=self.fade[1])
                self.fade = None
            elif previous_bg != self.background:
                self.fade = widget.cget("background"), self.fade[1], perf_counter()

    def colour(self, target: Any) -> bool:
        self.fade = None
        w = self.widget
        if not self.background or not self.mode.effects or not w.winfo_ismapped():
            return False
        a, b = str(w.cget("background")), str(target)
        try:
            w.winfo_rgb(a)
            w.winfo_rgb(b)
        except tk.TclError:
            return False
        self.fade = a, b, perf_counter()
        self.schedule()
        return True

    def input(self, event: tk.Event) -> None:
        if self.closed or not self.button:
            return
        kind = event.type
        self.hover = self.hover if kind not in (tk.EventType.Enter, tk.EventType.Leave) else kind == tk.EventType.Enter
        press = kind in (tk.EventType.ButtonPress, tk.EventType.KeyPress)
        cancel = kind in (tk.EventType.FocusOut, tk.EventType.Unmap)
        disabled = (self.widget.instate(["disabled"]) if isinstance(self.widget, ttk.Widget)
                    else str(self.widget.cget("state")) == "disabled")
        amount = 0. if cancel or disabled else .38 if press else .16 if self.hover else 0.
        if press or cancel or disabled or not self.mode.effects:
            self.pulse = None
            self.paint(amount)
        else:
            self.pulse = self.amount, amount, perf_counter()
            self.schedule()

    def paint(self, amount: float) -> None:
        self.amount = amount
        w = self.widget
        if isinstance(w, ttk.Widget):
            if amount:
                base = self.style.lookup(self.original, "foreground") or "black"
                self.style.configure(self.highlight, foreground=blend(w, base, "#007aff", amount*2))
                w.configure(style=self.highlight)
            else:
                w.configure(style=self.original)
        else:
            w.configure(foreground=blend(w, self.original, "#007aff", amount*2) if amount else self.original)

    def schedule(self) -> None:
        if self.clock is None and not self.closed:
            self.clock = self.widget.after(16, self.tick)

    def tick(self) -> None:
        self.clock = None
        if self.closed:
            return
        now = perf_counter()
        if self.layout and self.layout.moves:
            self.layout.tick(now)
        if self.fade and self.background:
            a, b, start = self.fade
            t = min(1., (now-start)*1000/self.background.duration_ms)
            self.widget.configure(background=b if t == 1 else blend(self.widget, a, b, t))
            if t == 1:
                self.fade = None
        if self.pulse and self.button:
            a, b, start = self.pulse
            t = min(1., (now-start)*1000/self.button.duration_ms)
            self.paint(a+(b-a)*t)
            if t == 1:
                self.pulse = None
        if self.pulse or self.fade or (self.layout and self.layout.moves):
            self.schedule()

    def disconnect(self) -> None:
        while self.unsubscribe:
            self.unsubscribe.pop()()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.disconnect()
        if self.clock:
            self.widget.after_cancel(self.clock)
        if self.layout:
            self.layout.close()
        if self.strip:
            self.strip.close()


def bind(widget: tk.Widget, policy: MotionPolicy, value: object) -> None:
    controller = state(widget)
    if not controller:
        if value is MISSING and policy.background == Motion.OFF:
            if not ((isinstance(widget, Buttons) and policy.button != Motion.OFF)
                    or (isinstance(widget, (*Frames, ttk.Notebook)) and policy.layout != Motion.OFF)):
                return
        controller = Controller(widget, policy)
    controller.bind(value)
