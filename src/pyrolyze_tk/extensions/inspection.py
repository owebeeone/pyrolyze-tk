#@pyrolyze
"""Native inspection canvas and checkable outlines for desktop panels."""
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pyrolyze.api import pyrolyze
import tkinter as tk
from tkinter import ttk, filedialog
from PIL import ImageTk
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk


@dataclass(frozen=True)
class Action:
    label: str
    invoke: Callable | None  # None requests the native image save dialog.
    enabled: bool = True
    tooltip: str = ""


@dataclass(frozen=True)
class ImageView:
    """Renderer exposes render(state, width, height), pick(x, y) and close()."""
    name: str
    state: object
    renderer: Callable
    command: Callable
    actions: tuple[Action, ...]
    position: tuple[int, int, bool]
    on_position: Callable
    theme: object
    background: str
    title: str
    message: str
    filename: str
    toast: str = ""
    # Opt into (steps, u, v) for wheel and zoom. Coordinates are centered,
    # right/up positive, in units of the shorter canvas dimension.
    cursor_zoom: bool = False


@dataclass(frozen=True)
class Row:
    key: object
    parent: object | None
    label: str
    value: object
    checked: bool | None
    selected: bool
    swatch: str = ""
    tooltip: str = ""


@dataclass(frozen=True)
class Outline:
    name: str
    headings: tuple[str, str]
    modes: tuple[str, ...]
    mode: int
    on_mode: Callable
    extra: Action
    rows: tuple[Row, ...]
    on_select: Callable
    on_check: Callable
    item_actions: tuple[Action, ...]
    actions: tuple[Action, ...]


class SurfaceBinding:
    """Keep the peer attached to its own host across tab moves."""
    widget = None

    def attach(self, host):
        self.widget = (Viewport if isinstance(self.spec, ImageView) else CheckTree)(host)
        self.widget.present(self.spec)

    def detach(self, host):
        if self.widget is not None and self.widget.host is host:
            self.widget.release()
            self.widget = None

    def update(self, spec):
        self.spec = spec
        if self.widget is not None:
            self.widget.present(spec)


class Gestures:
    """Use logical pixels and keep the original zoom centre throughout a drag."""
    buttons = frozenset()
    renderer = None
    anchor = None

    def point(self, x, y):
        w, h = self.size()
        span = max(1, min(w, h))
        return (x - w / 2) / span, (h / 2 - y) / span

    def zoom(self, kind, steps, anchor):
        self.spec.command(kind, (steps, *anchor) if self.spec.cursor_zoom else steps)

    def wheel(self, steps, x, y):
        self.dragging = True
        self.zoom("wheel", steps, self.point(x, y))

    def transition(self, buttons, x, y):
        self.dragging = bool(self.buttons)
        self.buttons = buttons
        self.last = x, y
        if 2 in buttons or {1, 3} <= buttons:
            self.anchor = self.anchor or self.point(x, y)
        else:
            self.anchor = None

    def down(self, button, x, y):
        if not self.buttons:
            self.spec.command("begin-drag")
        self.transition(self.buttons | {button}, x, y)

    def move(self, x, y):
        if not self.buttons:
            return
        dx, dy = x - self.last[0], y - self.last[1]
        if not self.dragging and self.buttons == {1} and abs(dx) + abs(dy) <= 3:
            return
        self.last = x, y
        self.dragging = True
        if self.anchor is not None:
            if dy:
                self.zoom("zoom", dy / 24, self.anchor)
        elif dx or dy:
            self.spec.command("move", (dx, dy, min(self.size()), self.buttons == {3}))

    def up(self, button, x, y):
        if button not in self.buttons:
            return
        pick = button == 1 and not self.dragging and self.renderer and (
            abs(x - self.last[0]) + abs(y - self.last[1]) <= 3)
        self.transition(self.buttons - {button}, x, y)
        if not self.buttons:
            self.spec.command("end-drag")
            if pick:
                self.spec.command("select", self.renderer.pick(int(x), int(y)))

    def image(self):
        from PIL import Image
        if self.renderer is None:
            self.renderer = self.spec.renderer()
        size = self.size()
        pixels, shape = self.renderer.render(self.spec.state, *size)
        image = Image.frombytes("RGBA", tuple(shape), bytes(pixels)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        return image if image.size == size else image.resize(size)


class Rows:
    def choose(self, key):
        self.spec.on_select(self.rows[key].value)

    def toggle(self, key):
        row = self.rows[key]
        self.spec.on_check(row.value, not row.checked)


@pyrolyze
def inspection(binding, spec):
    binding.update(spec)
    Tk.CFrame(on_mount=binding.attach, on_unmount=binding.detach)


class Viewport(Gestures):
    def __init__(self, host):
        self.host = host
        c = self.canvas = tk.Canvas(host, highlightthickness=0)
        c.place(relwidth=1, relheight=1)
        c.bind("<Configure>", lambda _: self.paint())
        c.bind("<Motion>", lambda e: self.move(e.x, e.y))
        for n in (1, 2, 3):
            button = 5 - n if n != 1 and c.tk.call("tk", "windowingsystem") == "aqua" else n
            c.bind(f"<ButtonPress-{n}>", lambda e, b=button: self.down(b, e.x, e.y))
            c.bind(f"<ButtonRelease-{n}>", lambda e, b=button: self.up(b, e.x, e.y))
        if c.tk.call("tk", "windowingsystem") == "x11":
            for n, steps in ((4, 1), (5, -1)):
                c.bind(f"<Button-{n}>", lambda e, s=steps: self.wheel(s, e.x, e.y))
        c.bind("<MouseWheel>", lambda e: self.wheel(
            e.delta / (120 if abs(e.delta) >= 120 else 1), e.x, e.y))
        self.tools = tk.Frame(c)

    def size(self):
        return self.canvas.winfo_width(), self.canvas.winfo_height()

    def paint(self):
        if min(self.size()) < 2:
            return
        c = self.canvas
        c.delete("all")
        c.configure(background=self.spec.background)
        try:
            self.photo = ImageTk.PhotoImage(self.image(), master=c)
            c.create_image(0, 0, image=self.photo, anchor="nw")
            message = self.spec.message or self.spec.toast
        except Exception as exc:
            message = str(exc)
        w, h = self.size()
        ink = getattr(self.spec.theme, "text", "white")
        c.create_text(w/2, h/2, text=message, fill=ink, width=w)
        c.create_text(w/2, 12, text=self.spec.title, fill=ink)

    def present(self, spec):
        self.spec = spec
        self.paint()
        for child in self.tools.winfo_children():
            child.destroy()
        x, y, expanded = spec.position
        grip = ttk.Label(self.tools, text="⠿")
        grip.grid(row=0, column=0)
        grip.bind("<B1-Motion>", lambda e: spec.on_position((
            max(0, e.x_root - self.canvas.winfo_rootx()),
            max(0, e.y_root - self.canvas.winfo_rooty()), expanded)))
        ttk.Button(self.tools, text="Tools −" if expanded else "Tools +",
                   command=lambda: spec.on_position((x, y, not expanded))).grid(row=0, column=1)
        if expanded:
            for i, action in enumerate(spec.actions):
                ttk.Button(self.tools, text=action.label, command=action.invoke or self.save,
                           state="normal" if action.enabled else "disabled").grid(row=i+1, columnspan=2)
        self.tools.place(x=x, y=y)

    def save(self):
        path = filedialog.asksaveasfilename(parent=self.canvas, initialfile=self.spec.filename,
                                            defaultextension=".png")
        if path:
            self.image().save(path, "PNG")

    def release(self):
        self.canvas.destroy()
        if self.renderer is not None:
            self.renderer.close()


class CheckTree(Rows):
    def __init__(self, host):
        self.host = host
        self.body = ttk.Frame(host)
        self.body.place(relwidth=1, relheight=1)
        self.mode = ttk.Combobox(self.body, state="readonly")
        self.mode.pack(fill="x")
        self.mode.bind("<<ComboboxSelected>>", lambda _: self.spec.on_mode(self.mode.current()))
        self.extra = ttk.Button(self.body)
        self.extra.pack(fill="x")
        tree = self.tree = ttk.Treeview(self.body, columns=("check",), selectmode="none")
        tree.column("#0", width=136, minwidth=40)
        tree.column("check", width=74, stretch=False)
        scroll = ttk.Scrollbar(self.body, command=tree.yview)
        scroll.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill="both", expand=True)
        tree.bind("<Button-1>", self.click)
        tree.bind("<Button-3>", self.popup)
        if tree.tk.call("tk", "windowingsystem") == "aqua":
            tree.bind("<Button-2>", self.popup)

    def click(self, event):
        row = self.tree.identify_row(event.y)
        if row and "indicator" not in self.tree.identify_element(event.x, event.y):
            if self.tree.identify_column(event.x) == "#1":
                self.toggle(self.keys[row])
            else:
                self.choose(self.keys[row])
            return "break"

    def popup(self, event):
        menu = tk.Menu(self.body, tearoff=False)
        row = self.tree.identify_row(event.y)
        if row:
            for action in self.spec.item_actions:
                menu.add_command(label=action.label, state="normal" if action.enabled else "disabled",
                                 command=partial(action.invoke, self.rows[self.keys[row]].value))
        for action in self.spec.actions:
            menu.add_command(label=action.label, command=action.invoke,
                             state="normal" if action.enabled else "disabled")
        menu.bind("<Unmap>", lambda _: menu.after_idle(menu.destroy))
        menu.tk_popup(event.x_root, event.y_root)

    def present(self, spec):
        self.spec = spec
        self.mode.configure(values=spec.modes)
        if spec.modes:
            self.mode.current(spec.mode)
        self.extra.configure(text=spec.extra.label, command=spec.extra.invoke,
                             state="normal" if spec.extra.enabled else "disabled")
        tree = self.tree
        for col, title in zip(("#0", "check"), spec.headings):
            tree.heading(col, text=title)
        old = tree.yview()[0]
        closed = {key for iid, key in getattr(self, "keys", {}).items() if not tree.item(iid, "open")}
        tree.delete(*tree.get_children())
        self.keys, ids = {}, {}
        self.rows = {r.key: r for r in spec.rows}
        selected = []
        for row in spec.rows:
            mark = "−" if row.checked is None else "✓" if row.checked else "□"
            iid = tree.insert(ids.get(row.parent, ""), "end", text=row.label,
                              values=(mark,), open=row.key not in closed)
            self.keys[iid] = row.key
            ids[row.key] = iid
            if row.selected:
                selected.append(iid)
        tree.selection_set(selected)
        tree.yview_moveto(old)
        if selected and not any(tree.bbox(iid) for iid in selected):
            tree.see(selected[0])

    def release(self):
        self.body.destroy()
