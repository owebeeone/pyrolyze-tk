# fmt: off
#@pyrolyze
# fmt: on
from dataclasses import dataclass, replace
from functools import partial
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk
from pyrolyze.api import use_grip
from pyrolyze.api import (
    advertise_mount,
    keyed,
    mount,
    mount_key,
    pyrolyze,
    use_effect,
    use_memo,
)
from pyrolyze.magic_tabs import FloatingOutlet
from pyrolyze.motion import Motion
from pyrolyze.windows import Window, child_windows
from pyrolyze_tk.extensions._tab_docking import TkDocking
from pyrolyze_tk.extensions._tab_strip import style_scrollbar
from pyrolyze_tk.extensions.magic_tabs import _hold_content, _Pane
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk
from pyrolyze_tk.motion import reduced_motion as reduced_motion
from pyrolyze_tk.native_host import mount_root as mount_root

from pyrolyze.desktop import PanelSurface

display_name = "Tk"


def focus_tab(docking, tab_id, region, caption):
    """Wait for the selected page to map before restoring keyboard focus."""
    if caption is not None:
        page = window = caption.window()
    else:
        pane = docking._panes.get(region)
        if pane is None:
            return False
        selected = pane.notebook.select()
        if pane.pages.get(selected) != tab_id:
            return False
        page = pane.notebook.nametowidget(selected)
        window = page.winfo_toplevel()
    if window.state() == "iconic":
        window.deiconify()
    if not page.winfo_viewable():
        return False
    window.lift()

    # The draggable header participates in normal keyboard traversal.
    # A Windows action should restore the input control below it.
    header = caption.float_header if caption else None

    def in_page(widget):
        if (widget is None or widget is header or widget.winfo_toplevel() != window
                or not widget.winfo_viewable()):
            return False
        while widget is not window:
            widget = widget.master
            if widget is page:
                return True
        return False

    target = window.focus_lastfor()
    if not in_page(target):
        target = page.tk_focusNext()
        if header is not None and target is header:
            target = header.tk_focusNext()
    (target if in_page(target) else page).focus_set()
    return True


@pyrolyze
def panel(owner):
    Tk.CFrame(on_mount=owner.attach, on_unmount=owner.detach)


class WallpaperLayer:
    def __init__(self, widget):
        self.widget = widget
        self.label = self.photo = None

    def bounds(self):
        w = self.widget
        if not w.winfo_ismapped():
            return None
        win = w.winfo_toplevel()
        x = w.winfo_rootx() - win.winfo_rootx()
        y = w.winfo_rooty() - win.winfo_rooty()
        return (win.winfo_width(), win.winfo_height()), (
            x,
            y,
            x + w.winfo_width(),
            y + w.winfo_height(),
        )

    def draw(self, part):
        w = self.widget
        self.photo = ImageTk.PhotoImage(part, master=w)
        if isinstance(w, tk.Canvas):
            w.delete("wall")
            w.create_image(0, 0, anchor="nw", image=self.photo, tags="wall")
            w.tag_lower("wall")
        else:
            if self.label is None:
                self.label = tk.Label(w, bd=0, highlightthickness=0, takefocus=False)
                self.label.place(relwidth=1, relheight=1)
            self.label.configure(image=self.photo)

    def clear(self):
        if isinstance(self.widget, tk.Canvas):
            self.widget.delete("wall")
        elif self.label is not None:
            self.label.destroy()
            self.label = None
        self.photo = None


class Docking(TkDocking):
    def _style_strip(self, notebook):
        super()._style_strip(notebook)
        # Keep the Magic Tabs header, but omit the native notebook client bezel.
        style = ttk.Style(notebook)
        name = "PyrolyzeDesktop." + str(notebook.cget("style"))
        style.layout(name, [("Notebook.padding", {"sticky": "nswe"})])
        style.configure(name, padding=0, borderwidth=0, tabposition="nw", tabmargins=0)
        notebook.configure(style=name)

    def attach(self, region, notebook, pages):
        super().attach(region, notebook, pages)
        self.workbench.host.backdrop.attach(notebook, WallpaperLayer(notebook), region)

    def detach(self, region, notebook):
        self.workbench.host.backdrop.detach(notebook)
        super().detach(region, notebook)

    def _release(self, event):
        if self._press and self._dragging and isinstance(self._press[0].source, str):
            drag, book, _ = self._press
            w = book.winfo_toplevel()
            x, y = event.x_root, event.y_root
            if not (
                w.winfo_rootx() <= x < w.winfo_rootx() + w.winfo_width()
                and w.winfo_rooty() <= y < w.winfo_rooty() + w.winfo_height()
            ):
                self.cancel()
                if self.workbench.presentation is drag.arrangement:
                    self.workbench.host.tear_out(drag.tab_id, (x, y))
                return "break"
        return super()._release(event)


@pyrolyze
def DockedTabs(board, state):
    docking = use_memo(lambda: Docking(board), deps=(board,))
    use_effect(lambda: board.host.bind_tabs(docking), deps=(docking,))
    use_effect(lambda: docking.project(state), deps=(docking, state))
    with Tk.CTtkFrame(
        motion=Motion.OFF, on_mount=docking.mount, on_unmount=docking.unmount
    ):
        for region in keyed(state.regions, key=lambda r: r.id):
            with mount(Tk.mounts.pack(side="left", fill="both", expand=True)):
                with _Pane(board, region, docking):
                    for tab in keyed(region.tabs, key=lambda t: t.id):
                        advertise_mount(
                            tab.mount_name,
                            target=mount_key(tab.mount_name),
                            expose=True,
                        )


@pyrolyze
def _FloatingPage(board, child):
    state = use_grip(board._presentation_ref())
    with Window(state.current_tab(child).title, on_close_requested=partial(board.request_window_close, child)):
        with Tk.CFrame(motion=Motion.OFF):
            with mount(Tk.mounts.pack(fill="x")):
                Tk.CFrame(on_mount=partial(board.host.attach_caption, child), on_unmount=board.host.detach_caption)
            with mount(Tk.mounts.pack(fill="both", expand=True)):
                with Tk.CTtkFrame(motion=Motion.OFF, on_mount=partial(_hold_content, board, child.tab.id)):
                    advertise_mount(child.tab.mount_name, target=Tk.mounts.pack(fill="both", expand=True), expose=True)


@pyrolyze
def surface(board, state):
    host = board.host
    with Window(
        host.title,
        width=1160,
        height=790,
        center=True,
        on_close_requested=host.request_close,
    ):
        # The menu and rail request their widths after mounting. Keep pack
        # in charge of both containers so it propagates those requests.
        with Tk.CFrame(motion=Motion.OFF):
            if getattr(host, "menu_only", False):
                with mount(Tk.mounts.pack(fill="x")):
                    Tk.CFrame(on_mount=host.bar.attach, on_unmount=host.bar.detach)
            else:
                with mount(Tk.mounts.pack(fill="y", side="left")):
                    with Tk.CFrame(motion=Motion.OFF):
                        with mount(Tk.mounts.pack(fill="x")):
                            Tk.CFrame(on_mount=host.bar.attach, on_unmount=host.bar.detach)
                        with mount(Tk.mounts.pack(fill="both", expand=True)):
                            Tk.CFrame(
                                on_mount=host.sidebar.attach, on_unmount=host.sidebar.detach
                            )
            with mount(Tk.mounts.pack(fill="both", expand=True)):
                with DockedTabs(board, state):
                    for region in keyed(state.regions, key=lambda r: r.id):
                        for tab in keyed(region.tabs, key=lambda t: t.id):
                            advertise_mount(
                                tab.mount_name,
                                target=mount_key(tab.mount_name),
                                expose=True,
                            )
        with mount(child_windows):
            FloatingOutlet(board)
            for child in keyed(state.floating, key=lambda f: f):
                with _FloatingPage(board, child):
                    advertise_mount(
                        child.tab.mount_name,
                        target=mount_key(child.tab.mount_name),
                        expose=True,
                    )


def _window_scheme(window, palette):
    if window.tk.call("tk", "windowingsystem") == "win32":
        from pyrolyze._windows_caption import apply_caption

        apply_caption(window.winfo_id(), dark=palette.scheme == "dark",
                      canvas=palette.canvas, text=palette.text)
        return
    # Aqua draws the notebook, title bar and scrollbars using the window appearance.
    command = "tk::unsupported::MacWindowStyle"
    if window.tk.call("tk", "windowingsystem") != "aqua":
        return
    try:
        mode = "darkaqua" if palette.scheme == "dark" else "aqua"
        if window.tk.call(command, "appearance", window) != mode:
            window.tk.call(command, "appearance", window, mode)
    except tk.TclError:
        # Older Aqua builds lack per-window appearance support.
        pass


class _CaptionGrip(tk.Toplevel):
    """A tool owned by the floating window, confined to its Win32 caption.

    Tk cannot place child widgets outside the client area. Only the grip is
    borderless. The owner keeps the system menu, caption buttons and frame.
    """

    def __init__(self, window, metrics, *, leading=False):
        super().__init__(window)
        self.withdraw()
        self.overrideredirect(True)
        self.metrics = metrics
        self.leading = leading
        self.bind("<Map>", self._own, add=True)
        self.protocol(
            "WM_DELETE_WINDOW", lambda: window.tk.call(window.protocol("WM_DELETE_WINDOW"))
        )
        self.bindings = [
            (event, window.bind(event, self.follow, add=True))
            for event in ("<Configure>", "<Map>", "<Unmap>")
        ]

    def _own(self, event):
        if event.widget is not self:
            return
        # Tk's override-redirect wrapper ignores wm transient on Windows.
        # Assign the native owner on each map, never global topmost status.
        import ctypes as c

        user = c.windll.user32
        user.GetAncestor.restype = c.c_void_p
        owner = user.GetAncestor(c.c_void_p(self.master.winfo_id()), 2)
        popup = user.GetAncestor(c.c_void_p(self.winfo_id()), 2)
        set_long = getattr(user, "SetWindowLongPtrW", user.SetWindowLongW)
        set_long.restype = c.c_void_p
        set_long(c.c_void_p(popup), -8, c.c_void_p(owner))  # GWLP_HWNDPARENT
        self.lift(self.master)

    def follow(self, event=None):
        w = self.master
        if event is not None and event.widget is not w:
            return
        if (not w.winfo_ismapped() or w.state() not in ("normal", "zoomed")
                or w.attributes("-fullscreen")):
            self.withdraw()
            return
        height, buttons = self.metrics()
        width = 116
        # The origin is the top left of the client, below the caption.
        x = (w.winfo_rootx() if self.leading else
             w.winfo_rootx() + w.winfo_width() - buttons - width - 12)
        y = w.winfo_rooty() - height + (2 if w.state() == "zoomed" else 0)
        self.geometry(f"{width}x{height - 4}+{x}+{y}")
        if self.state() == "withdrawn":
            self.deiconify()

    def destroy(self):
        for event, binding in self.bindings:
            self.master.unbind(event, binding)
        super().destroy()


def _caption_grip(window, *, leading=False):
    import ctypes as c

    user = c.windll.user32
    if (window.overrideredirect() or window.attributes("-toolwindow")
            or not hasattr(user, "GetSystemMetricsForDpi")):
        return None

    def metrics():
        # Tk coordinates already use the process's DPI awareness.
        dpi = user.GetDpiForWindow(c.c_void_p(window.winfo_id())) or 96
        height = user.GetSystemMetricsForDpi(4, dpi)  # SM_CYCAPTION
        buttons = round(3 * 46 * dpi / 96)
        return height, buttons

    height, buttons = metrics()
    if height < 20:
        return None
    width, minimum = window.minsize()
    window.minsize(max(width, buttons + 270), minimum)
    return _CaptionGrip(window, metrics, leading=leading)


class _Header:
    def window(self):
        return self.widget.winfo_toplevel()

    def create_header(self):
        window = self.window()
        self.unified = False
        system = window.tk.call("tk", "windowingsystem")
        self.caption = _caption_grip(window) if system == "win32" else None
        if self.caption is not None:
            self.unified = True
        if system == "aqua":
            try:
                masks = window.tk.splitlist(
                    window.tk.call("wm", "attributes", window, "-stylemask")
                )
                if "fullsizecontentview" not in masks:
                    window.tk.call(
                        "wm",
                        "attributes",
                        window,
                        "-stylemask",
                        (*masks, "fullsizecontentview"),
                    )
                width, height = window.minsize()
                window.minsize(max(390, width), height)
                self.unified = True
            except tk.TclError:
                # Aqua Tk 8.6 lacks the full-size content style.
                pass
        return tk.Label(
            self.caption or self.widget,
            cursor="hand2",
            anchor="w",
            padx=10,
            font=("TkDefaultFont", -13, "bold"),
            takefocus=True,
        )

    def remove_header(self):
        if self.caption is not None:
            self.caption.destroy()
            self.caption = None
        else:
            self.float_header.destroy()

    def place_float(self, point):
        w = self.window()
        x, y = point
        w.geometry(f"640x480+{x - 320}+{y - 12}")
        w.lift()

    def layout_header(self):
        top = self.header_height
        if self.float_header is not None:
            self.float_header.configure(
                text=self.header_text, bg=self.t.accent, fg=self.t.on_accent
            )
            if self.caption is not None:
                self.header_height = top = 0
                self.float_header.configure(text="⠿  Drag to dock", anchor="center")
                self.float_header.pack(expand=True, fill="both")
                self.caption.follow()
            elif self.unified:
                self.header_height = top = max(32, top)
                self.float_header.configure(text="⠿  Drag to dock", anchor="center")
                self.float_header.place(
                    relx=1, x=-10, y=4, anchor="ne", width=116, height=22
                )
            else:
                self.float_header.place(x=0, y=0, relwidth=1, height=top)
        return top


@dataclass
class Caption(_Header):
    widget: object
    shell: object
    floating: object
    float_header: object = None
    last: object = None

    def width(self):
        return self.window().winfo_width()

    def arrange(self):
        _window_scheme(self.window(), self.t)
        top = self.layout_header()
        self.widget.configure(height=max(1, top), bg=self.t.canvas)
        if not top:
            self.widget.pack_forget()


class SliderRow(tk.Frame):
    """A native integer track. Only user changes invoke the panel action."""

    def __init__(self, body, surface, key):
        super().__init__(body)
        self.surface = surface
        self.key = key
        self.tick = tk.IntVar(self)
        self.less = ttk.Button(self, text="−", width=2, command=lambda: self.step(-1))
        self.more = ttk.Button(self, text="+", width=2, command=lambda: self.step(1))
        self.track = tk.Scale(self, orient="horizontal", showvalue=False, resolution=1,
                              variable=self.tick, command=self.changed, takefocus=True, bd=0)
        self.less.pack(side="left")
        self.more.pack(side="right")
        self.track.pack(fill="both", expand=True)
        for child in (self.track, self.less, self.more):
            child.bind("<FocusIn>", lambda e: surface.ensure(self))
            child.bind("<MouseWheel>", self.scroll)

    def scroll(self, event):
        self.surface.wheel(event)
        return "break"

    def step(self, direction):
        self.track.set(self.tick.get() + direction)

    def changed(self, value):
        item = self.surface.items.get(self.key)
        if item and int(float(value)) != round((item.value - item.minimum) / item.step):
            self.surface.invoke(self.key, item.minimum + int(float(value)) * item.step)

    def present(self, item):
        end = round((item.maximum - item.minimum) / item.step)
        tick = round((item.value - item.minimum) / item.step)
        self.configure(bg=self.surface.bg)
        self.track.configure(to=end, state="normal" if item.enabled else "disabled",
                             bg=self.surface.bg, troughcolor=self.surface.t.panel)
        self.tick.set(tick)
        self.less.configure(state="normal" if item.enabled and tick > 0 else "disabled")
        self.more.configure(state="normal" if item.enabled and tick < end else "disabled")


def popup_choices(button):
    surface, key = button.panel_binding
    menu = tk.Menu(button, tearoff=False)
    menu.flags = []
    menu.bind("<Unmap>", lambda _: menu.after_idle(menu.destroy))
    for choice in surface.items[key].menu_actions:
        menu.flags.append(tk.BooleanVar(menu, value=choice.checked))
        menu.add_checkbutton(
            label=choice.label,
            variable=menu.flags[-1],
            command=partial(surface.choose, key, choice.object_name),
        )
    menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())


class Surface(_Header, PanelSurface):
    supports_slider = True

    def __init__(self, w, m):
        super().__init__(w, m)
        self.accessories = {}
        self._keys = {}
        self._unmount = {}
        self.caption = None
        self.body = tk.Canvas(w, highlightthickness=0)
        self.body.place(relwidth=1, relheight=1)
        if self.kind == "bar":
            self.shell.backdrop.attach(w, WallpaperLayer(self.body))
        self.scroll = ttk.Scrollbar(w, command=self.body.yview)
        self._scroll_palette = None
        self.style = ttk.Style(w)
        self.body.configure(yscrollcommand=self.scroll.set)
        self.body.bind("<MouseWheel>", self.wheel)
        if self.kind == "rail":
            handle = self.handle = tk.Frame(
                w, cursor="sb_h_double_arrow", takefocus=True, highlightthickness=1
            )
            handle.bind("<ButtonPress-1>", self.start)
            handle.bind(
                "<B1-Motion>", lambda e: self.shell.resize(e.x_root - self.delta)
            )
            for key, delta in (("Left", -10), ("Right", 10)):
                handle.bind(
                    "<" + key + ">",
                    lambda e, i=delta: self.shell.resize(self.shell.sidebar_width + i),
                )

    def start(self, e):
        self.delta = e.x_root - self.shell.sidebar_width

    def wheel(self, e):
        if self.kind != "bar":
            self.body.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def viewport_height(self):
        return self.widget.winfo_height()

    def width(self):
        return self.widget.winfo_width() - 18

    def begin(self, width):
        if self.kind == "bar" or self.floating is not None:
            _window_scheme(self.window(), self.t)
        top = self.layout_header()
        self.body.place_configure(y=top, height=-top)
        self.body.configure(bg=self.bg, yscrollincrement=25)
        if self.kind != "bar" and self.t != self._scroll_palette:
            style_scrollbar(self.scroll, self.t.tab_colors())
            self._scroll_palette = self.t
        if self.kind == "bar":
            h = round(64 * self.a.zoom)
            self.widget.configure(width=self.shell.menu_width(), height=h)
        if self.kind == "rail":
            self.widget.configure(width=width)
            self.handle.configure(bg=self.t.accent)
            if width > 100:
                self.handle.place(relx=1, anchor="ne", relheight=1, width=7)
            else:
                self.handle.place_forget()

    def button_style(self, kind, size):
        # Aqua's native button face ignores bg. Keep ttk's button bindings and
        # draw a colourable face without changing the interpreter's theme.
        style = self.style
        role = kind if kind in ("primary", "card") else "button"
        name = f"{self.a.theme}-{self.kind}-{role}-{size}.PyrolyzeDesktop.TButton"
        if style.configure(name):
            return name
        t = self.t
        primary = role == "primary"
        ink = t.on_accent if primary else t.text
        if "PyrolyzeDesktop.fill" not in style.element_names():
            style.element_create("PyrolyzeDesktop.fill", "from", "default", "fill")
            label = ("Button.label", {"sticky": "nswe"})
            focus = ("Button.focus", {"sticky": "nswe", "children": [label]})
            style.layout(
                "PyrolyzeDesktop.TButton",
                [("PyrolyzeDesktop.fill", {"sticky": "nswe", "children": [focus]})],
            )
        style.configure(
            name,
            background=t.accent if primary else self.bg,
            foreground=ink,
            focuscolor=ink,
            font=("Segoe UI", -size),
            anchor="w" if role == "card" else "center",
        )
        style.map(
            name,
            background=[
                ("disabled", self.bg),
                ("pressed", t.canvas),
                ("active", t.window if self.kind == "rail" else t.panel),
            ],
            foreground=[
                ("disabled", "#868e99"),
                ("pressed", t.text),
                ("active", t.text),
            ],
        )
        return name

    def put(self, item, box, size):
        key = item.id
        created = key not in self.controls
        closing = getattr(item, "close_action", None)
        x, y, w, h = box
        if closing or getattr(item, "copy_text", ""):
            pad = min(48, max(1, w // 3))
            box = x, y, max(1, w - pad), h
            label = getattr(item, "close_label", "Close") if closing else getattr(item, "copy_label", "Copy")
        else:
            self._remove_accessory(key)
            label = None
        self._put(item, box, size)
        c = self.controls[key]
        self._keys[c] = key
        c.panel_binding = self, key
        if label is not None:
            if key not in self.accessories:
                btn = ttk.Button(self.body, command=partial(self.accessory, key))
                self.accessories[key] = btn
                btn.slot = self.body.create_window(0, 0, window=btn, anchor="nw")
            btn = self.accessories[key]
            btn.configure(text="×" if closing else "Copy", state="normal" if item.enabled else "disabled")
            self.body.coords(btn.slot, x + w - pad, y)
            self.body.itemconfigure(btn.slot, width=pad, height=h)
        if created:
            if unmount := getattr(item, "on_unmount", None):
                self._unmount[c] = unmount
            if mount := getattr(item, "on_mount", None):
                mount(c)

    def _remove_accessory(self, key):
        button = self.accessories.pop(key, None)
        if button is not None:
            self.body.delete(button.slot)
            button.destroy()

    def _detach(self, c):
        self._remove_accessory(self._keys.pop(c))
        if unmount := self._unmount.pop(c, None):
            unmount(c)

    def choose(self, key, name):
        item = self.items.get(key)
        if item and item.enabled and id(self.widget) in self.shell.views:
            for choice in getattr(item, "menu_actions", ()):
                if choice.object_name == name:
                    self.mount.invoke(replace(item, action=choice.action))
                    return

    def accessory(self, key):
        # Resolve at click time so a refresh never leaves stale callbacks.
        item = self.items.get(key)
        if not item or not item.enabled or id(self.widget) not in self.shell.views:
            return
        if action := getattr(item, "close_action", None):
            self.mount.invoke(replace(item, action=action))
        elif text := getattr(item, "copy_text", ""):
            self.widget.clipboard_clear()
            self.widget.clipboard_append(text)

    def _put(self, item, box, size):
        key = item.id
        t = self.t
        x, y, w, h = box
        if self.kind == "rail":
            w = max(1, w - 2)
        if key not in self.controls:
            if item.kind in ("heading", "number", "label", "hint"):
                c = tk.Label(
                    self.body,
                    anchor="e" if item.kind == "number" else "w",
                    justify="left",
                )
            elif item.kind == "slider":
                c = SliderRow(self.body, self, key)
            elif item.kind == "input":
                c = tk.Entry(self.body)
                c.bind("<KeyRelease>", lambda e: self.invoke(key, c.get()))
                c.bind(
                    "<<Paste>>",
                    lambda e: c.after_idle(lambda: self.invoke(key, c.get())),
                )
            else:
                c = ttk.Button(
                    self.body,
                    command=lambda: self.invoke(key),
                    compound="left",
                    cursor="hand2",
                )
                if not c.bind_class("TButton", "<Return>"):
                    c.bind("<Return>", lambda e: c.invoke())
            c.frame = self.body.create_rectangle(x, y, x + w, y + h, width=0)
            c.slot = self.body.create_window(x, y, anchor="nw", window=c)
            c.bind("<MouseWheel>", self.wheel)
            c.bind("<FocusIn>", lambda e: self.ensure(c))
            self.controls[key] = c
        c = self.controls[key]
        selected = item.kind in ("choice", "card", "check") and item.value
        border = 0 if isinstance(c, tk.Label) else 2 if selected else 1
        self.body.coords(c.frame, x, y, x + w, y + h)
        edge = t.window if self.kind == "rail" else t.panel
        self.body.itemconfigure(
            c.frame, fill=t.accent if selected else edge if border else self.bg
        )
        self.body.coords(c.slot, x + border, y + border)
        self.body.itemconfigure(
            c.slot, width=max(1, w - 2 * border), height=max(1, h - 2 * border)
        )
        state = "normal" if item.enabled else "disabled"
        if isinstance(c, SliderRow):
            c.present(item)
            return
        if isinstance(c, ttk.Button):
            c.configure(
                style=self.button_style(item.kind, size),
                text=("✓ " if selected else "") + item.label,
                state=state,
            )
            if item.kind == "card" and item.image is not None:
                c.photo = ImageTk.PhotoImage(item.image, master=c)
                c.configure(image=c.photo)
            return
        c.configure(
            bg=self.bg,
            fg=t.text,
            highlightthickness=2,
            highlightcolor=t.text,
            highlightbackground=self.bg,
            font=("Segoe UI", -size, "bold" if item.kind == "heading" else "normal"),
            bd=0,
        )
        if isinstance(c, tk.Entry):
            c.configure(
                state="normal",
                insertbackground=t.text,
                relief="flat",
                bd=0,
                disabledbackground=t.panel,
            )
            if not hasattr(c, "hint"):
                c.hint = tk.Label(c, anchor="w")
                c.hint.bind("<Button-1>", lambda e: c.focus_set())
                c.bind("<FocusIn>", lambda e: c.hint.place_forget(), add="+")
                c.bind("<FocusOut>", lambda e: setattr(self, "last", None))
            c.hint.configure(
                text=item.label,
                bg=self.bg if item.enabled else t.panel,
                fg="#858c98",
                font=("Segoe UI", -size),
            )
            if not item.value and c.focus_get() != c:
                c.hint.place(x=3, relwidth=1, relheight=1)
            else:
                c.hint.place_forget()
            if c.get() != item.value:
                c.delete(0, "end")
                c.insert(0, item.value)
        else:
            c.configure(text=item.label, wraplength=w)
        c.configure(state=state)

    def ensure(self, c):
        y = self.body.coords(c.slot)[1]
        if y < self.body.canvasy(0) or y + c.winfo_height() > self.body.canvasy(
            self.body.winfo_height()
        ):
            self.body.yview_moveto(max(0, y - 8) / self.height)

    def end(self, height):
        self.height = height
        self.body.configure(scrollregion=(0, 0, self.widget.winfo_width(), height))
        if (
            self.kind != "bar"
            and height > self.widget.winfo_height() - self.header_height
            and self.items
        ):
            self.scroll.place(
                y=self.header_height,
                height=-self.header_height,
                relx=1,
                x=-7 if self.kind == "rail" else 0,
                anchor="ne",
                relheight=1,
                width=13,
            )
        else:
            self.scroll.place_forget()

    def remove(self, c):
        self._detach(c)
        self.body.delete(c.slot)
        self.body.delete(c.frame)
        c.destroy()

    def close(self):
        for control in tuple(self._keys):
            self._detach(control)
        self.shell.backdrop.detach(self.widget)
        if self.caption is not None and self.caption.winfo_exists():
            self.remove_header()
        for w in (
            self.body,
            self.scroll,
            self.float_header,
            getattr(self, "handle", None),
        ):
            if w and w.winfo_exists():
                w.destroy()

    def focus_control(self, key):
        self.controls[key].focus_set()

    def focus(self):
        self.controls["menu"].focus_set()

    def menu(self, items):
        m = tk.Menu(self.widget, tearoff=False, bg=self.t.window, fg=self.t.text)
        for item in items:
            m.add_command(
                label=item.label,
                state="normal" if item.enabled and item.action else "disabled",
                command=lambda i=item: self.shell.invoke_menu(i),
            )
        b = self.controls["menu"]
        m.bind("<Unmap>", lambda e: m.after_idle(m.destroy))
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        if m.winfo_exists():
            b.wait_window(m)


class TitleMenu(PanelSurface):
    """Use an owned caption button on Windows, a compact toolbar elsewhere."""

    menu = Surface.menu
    focus = Surface.focus
    focus_control = Surface.focus_control

    def __init__(self, widget, mount):
        super().__init__(widget, mount)
        self.overlay = None
        window = self.window()
        self.caption = (
            _caption_grip(window, leading=True)
            if window.tk.call("tk", "windowingsystem") == "win32" else None
        )
        button = tk.Button(
            self.caption or widget, command=lambda: self.invoke("menu"),
            relief="flat", bd=0, padx=8, cursor="hand2", takefocus=True,
        )
        button.pack(side="left", fill="both", expand=self.caption is not None)
        self.controls["menu"] = button
        self.icon_binding = window.bind("<<WindowIconChanged>>", self._icon_changed, add="+")
        if self.caption is not None:
            widget.pack_forget()

    def window(self):
        return self.widget.winfo_toplevel()

    def refresh(self):
        self.t = self.shell.appearance.palette
        self.items = {item.id: item for item in self.mount.items()}
        item = self.items["menu"]
        _window_scheme(self.window(), self.t)
        self.widget.configure(bg=self.t.canvas)
        icon_image = getattr(self.window(), "icon_image", None)
        self.icon = icon_image(24) if icon_image else None  # Tk keeps no reference.
        self.controls["menu"].configure(
            image=self.icon or "", compound="left",
            text=("  " if self.icon else "☰  ") + item.label, bg=self.t.canvas, fg=self.t.text,
            activebackground=self.t.panel, activeforeground=self.t.text,
            font=("TkDefaultFont", -13),
            state="normal" if item.enabled else "disabled",
        )
        if self.caption is not None:
            self.caption.follow()
        if getattr(self.shell, "navigation_overlay", False):
            if self.overlay is None:
                self.overlay = tk.Frame(self.window())
                self.shell.sidebar.attach(self.overlay)
            width = self.shell.rail_width()
            visible = self.shell.overlay_width()
            top = (0 if self.caption is not None else
                   self.widget.winfo_rooty() - self.window().winfo_rooty() + self.widget.winfo_height())
            if visible:
                self.overlay.place(x=visible - width, y=top, width=width,
                                   relheight=1, height=-top)
                self.overlay.lift()
            else:
                self.overlay.place_forget()

    def _icon_changed(self, event):
        # Toplevel bindings also receive events from the widgets inside it.
        if event.widget is self.window() and self.controls:
            self.refresh()

    def close(self):
        self.window().unbind("<<WindowIconChanged>>", self.icon_binding)
        if self.overlay is not None:
            self.shell.sidebar.detach(self.overlay)
            self.overlay.destroy()
            self.overlay = None
        if self.caption is not None:
            self.caption.destroy()
        else:
            self.controls["menu"].destroy()
        self.controls.clear()


def run(root, host, seconds):
    w = root.host.root
    host.set_quit(w.quit)

    def tick():
        nonlocal job
        host.tick()
        job = w.after(32, tick)

    def shortcut(e):
        chord = (
            "Mod+"
            + ("Shift+" if e.state & 1 else "")
            + ("/" if e.keysym == "slash" else e.keysym)
        )
        if not isinstance(e.widget, tk.Entry) and host.shortcut(chord):
            return "break"

    w.bind_all("<Control-Key>", shortcut, add="+")
    job = w.after(32, tick)
    timeout = w.after(round(1000 * seconds), w.quit) if seconds else None
    try:
        return root.host.run()
    finally:
        w.after_cancel(job)
        if timeout:
            w.after_cancel(timeout)


def window_size(window):
    if window.state() == "normal" and window.winfo_ismapped() and not window.attributes("-fullscreen"):
        width, height = window.winfo_width(), window.winfo_height()
        if width > 1 and height > 1:
            return width, height


def resize_window(window, width, height):
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    width = min(max(600, width), max(1, sw - 24))
    height = min(max(400, height), max(1, sh - 90))
    window.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 2}")


def placement(window):
    """Return a callback that restores the main window geometry."""
    geometry = window.geometry()
    return lambda w: w.geometry(geometry)
