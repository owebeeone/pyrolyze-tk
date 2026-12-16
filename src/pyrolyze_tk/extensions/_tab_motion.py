"""Temporary header painting over ttk's real notebook tabs."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from time import perf_counter
import tkinter as tk
from tkinter import ttk

from pyrolyze.magic_tabs import TabId
from pyrolyze.magic_tabs.drag import PaneHit, TabHit, contains
from pyrolyze_tk import motion
from pyrolyze_tk.motion import Move, Rect

from ._tab_strip import tab_font


class Strip:
    def __init__(self, owner: motion.Controller, pages: dict[str, TabId], measure: Callable[[], PaneHit | None]):
        self.owner = owner
        self.book = book = owner.widget
        self.pages = pages
        self.measure = measure
        self.targets: dict[TabId, Rect] = {}
        self.display: dict[TabId, Rect] = {}
        self.moves: dict[TabId, Move] = {}
        self.pending: str | None = None
        self.clock: str | None = None
        self.paused: float | None = None
        self.closed = False
        self.canvas = tk.Canvas(book, highlightthickness=0, bd=0, takefocus=False, cursor="hand2",
                                background=ttk.Style(book).lookup("TNotebook", "background") or "#efefef")
        for seq in ("<ButtonPress-1>", "<B1-Motion>", "<ButtonRelease-1>", "<MouseWheel>"):
            self.canvas.bind(seq, lambda e, s=seq: self.forward(s, e))
        book.bind("<Map>", self.schedule, add=True)
        book.bind("<Configure>", self.schedule, add=True)
        owner.strip = self

    def forward(self, sequence: str, event: tk.Event) -> str:
        x, y = event.x_root - self.book.winfo_rootx(), event.y_root - self.book.winfo_rooty()
        opts = {"delta": event.delta} if sequence == "<MouseWheel>" else {}
        self.book.event_generate(sequence, x=x, y=y, rootx=event.x_root, rooty=event.y_root,
                                 state=event.state, **opts)
        return "break"

    def schedule(self, event: tk.Event | None = None) -> None:
        if not self.closed and self.pending is None:
            self.pending = self.book.after_idle(self.sync)

    def sync(self) -> None:
        self.pending = None
        if self.closed or not self.book.winfo_ismapped():
            return
        hit = self.measure()
        if hit is None:
            return
        x, y = self.book.winfo_rootx(), self.book.winfo_rooty()
        targets = {tab.tab_id: (a-x, b-y, w, h) for tab in hit.tabs for a,b,w,h in (tab.bounds,)}
        if targets == self.targets:
            return
        old = self.targets
        self.targets = targets
        if old and tuple(old) != tuple(targets):
            self.refresh()
        else:
            self.finish()

    def refresh(self) -> None:
        if self.closed:
            return
        if not self.owner.recipe or self.owner.system_reduced():
            self.finish()
            return
        old, self.moves = self.moves, {}
        for key, end in self.targets.items():
            x,y,w,h = end
            start = self.display.get(key, (x, y+min(10,h), w, h))
            if start != end:
                move = Move(start, end)
                if key in old:
                    move.speed = old[key].velocity
                self.moves[key] = move
        if not self.moves:
            self.finish()
            return
        self.started = self.paused or perf_counter()
        height = max(y+h for _,y,_,h in self.targets.values())
        self.canvas.place(x=0, y=0, relwidth=1, height=height, bordermode="outside")
        self.book.tk.call("raise", self.canvas._w)
        self.draw(0.)
        self.schedule_tick()

    def schedule_tick(self) -> None:
        if self.clock is None and self.paused is None and self.moves:
            # Budget for drawing time too, especially on a remote desktop.
            remaining = self.owner.recipe.seconds - (perf_counter() - self.started)
            self.clock = self.book.after(max(1, min(14, round(remaining * 1000))), self.tick)

    def tick(self) -> None:
        self.clock = None
        if self.closed or self.paused is not None:
            return
        elapsed = perf_counter() - self.started
        if not self.owner.recipe or self.owner.system_reduced() or elapsed >= self.owner.recipe.seconds:
            self.finish()
        else:
            self.draw(elapsed)
            self.schedule_tick()

    def paint_order(self) -> list[str]:
        pages = [p for p in self.book.tabs() if self.pages.get(p) in self.display]
        selected = self.book.select()
        if selected in pages:
            pages.remove(selected)
            pages.append(selected)
        return pages

    def draw(self, elapsed: float) -> None:
        self.display = self.targets.copy()
        for key, move in self.moves.items():
            self.display[key] = move.sample(self.owner.recipe, elapsed)
        cv = self.canvas
        colors = getattr(self.book, "_magic_tabs_colors", {})
        if "canvas" in colors:
            cv.configure(background=colors["canvas"])
        cv.delete("all")
        scale = getattr(self.book, "_magic_tabs_scale", 1.0)
        font = tab_font(self.book)
        for page in self.paint_order():
            x,y,w,h = self.display[self.pages[page]]
            selected = page == self.book.select()
            fill = colors.get("selected", "#193b60") if selected else colors.get("idle", "#dce5ef")
            cv.create_polygon(x+6,y,x+w,y,x+w-6,y+h,x,y+h,fill=fill)
            if selected:
                cv.create_rectangle(x+1,y+h-3,x+w-6,y+h,fill=colors.get("underline", "#2688f2"),outline="")
                if self.book.focus_get() == self.book:
                    cv.create_rectangle(x+7,y+2,x+w-8,y+h-5,outline=colors.get("selected_text", "white"))
            if getattr(self.book, "_magic_tabs_closable", False) and selected:
                ink = colors.get("selected_text", "white")
                for dy in (-4, 4):
                    cv.create_line(x+w-20*scale, y+h//2-dy*scale, x+w-12*scale, y+h//2+dy*scale, fill=ink)
            grip = colors.get("selected_grip", "#adcdf0") if selected else colors.get("grip", "#607995")
            for dx in (10,14):
                for dy in (-4,0,4):
                    cy = y+h//2+dy*scale
                    cv.create_rectangle(x+dx*scale,cy,x+(dx+2)*scale,cy+2*scale,fill=grip,outline="")
            cv.create_text(x+20*scale,y+h//2,anchor="w",text=self.book.tab(page,"text"),
                           fill=colors.get("selected_text", "white") if selected else colors.get("text", "#1f3853"),font=font)

    def index(self, x: int, y: int) -> int:
        for page in reversed(self.paint_order()):
            if contains(self.display[self.pages[page]], (x,y)):
                return self.book.tabs().index(page)
        raise tk.TclError("no visible tab at point")

    def drop_hit(self, hit: PaneHit, point: tuple[int,int]) -> PaneHit | None:
        if not self.moves or not hit.strip or not contains(hit.strip, point):
            return hit
        try:
            index = self.index(point[0]-self.book.winfo_rootx(), point[1]-self.book.winfo_rooty())
        except tk.TclError:
            return None
        ids = hit.attached_ids
        key = ids[index]
        x,y,w,h = self.display[key]
        x += self.book.winfo_rootx()
        y += self.book.winfo_rooty()
        slots = (TabHit(key,(x,y,w,h)),)
        if index+1 < len(ids):
            edge = x-w if hit.right_to_left else x+w
            slots += (TabHit(ids[index+1],(edge,y,w,h)),)
        return replace(hit, tabs=slots)

    def pause(self, pause: bool) -> None:
        if pause and self.paused is None:
            self.paused = perf_counter()
        elif not pause and self.paused is not None:
            if self.moves:
                self.started += perf_counter()-self.paused
            self.paused = None
            self.schedule_tick()

    def finish(self) -> None:
        self.display = self.targets.copy()
        self.moves.clear()
        if self.clock:
            self.book.after_cancel(self.clock)
            self.clock = None
        if self.canvas.winfo_exists():
            self.canvas.place_forget()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            if self.pending:
                self.book.after_cancel(self.pending)
            self.finish()
            self.owner.strip = None
