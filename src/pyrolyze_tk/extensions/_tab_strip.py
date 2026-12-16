"""Scoped ttk faces for draggable tabs. Notebook still owns input and text."""

from tkinter import PhotoImage
from tkinter.font import nametofont
from tkinter.ttk import Notebook, Scrollbar, Style

_STYLE = "MagicTabs.TNotebook"
_PADDING = (20, 4, 10, 5)
_CLOSE_PADDING = (20, 4, 27, 5)


def tab_font(notebook: Notebook):
    return Style(notebook).lookup(str(notebook.cget("style")) + ".Tab", "font") or "TkDefaultFont"


def _scaled(notebook, values):
    scale = getattr(notebook, "_magic_tabs_scale", 1.0)
    return tuple(round(x * scale) for x in values)


def scale_strip(notebook: Notebook, zoom: float, font_scale: float) -> None:
    pixels = max(7, round(13 * zoom * font_scale))
    notebook._magic_tabs_font = (nametofont("TkDefaultFont", root=notebook).actual("family"), -pixels)
    notebook._magic_tabs_scale = max(0.7, round(zoom * font_scale, 4))
    set_strip_colors(notebook, getattr(notebook, "_magic_tabs_colors", {}))


def _face(notebook: Notebook, fill: str, *, selected=False, focus=False, hover=False, colors=None) -> PhotoImage:
    # Scale the end caps along with the padding, leaving the centre stretchable.
    width = 48 if getattr(notebook, "_magic_tabs_closable", False) else 28
    w, h = _scaled(notebook, (width, 28))
    image = PhotoImage(master=notebook, width=w, height=h)

    def paint(color, bounds):
        x, y, right, bottom = _scaled(notebook, bounds)
        image.put(color, to=(x, y, max(x + 1, right), max(y + 1, bottom)))

    colors = colors or {}
    dot = colors.get("selected_grip", "#adcdf0") if selected else colors.get("grip", "#607995")
    for y in range(28):
        left = 6 - y // 5
        right = width - y // 5
        paint(colors.get("underline", "#2688f2") if selected and y >= 25 else fill, (left, y, right, y + 1))
    for x in (10, 14):
        for y in (8, 12, 16):
            paint(dot, (x, y, x + 2, y + 2))
    if width == 48 and (selected or hover):
        ink = colors.get("selected_text", "#ffffff") if selected else colors.get("text", "#1f3853")
        for dx in range(-4, 5):
            for y in (13 + dx, 13 - dx):
                paint(ink, (width - 17 + dx, y, width - 15 + dx, y + 1))
    if focus:
        for edge in ((7, 2, width - 7, 3), (7, 22, width - 7, 23), (7, 2, 8, 23), (width - 8, 2, width - 7, 23)):
            paint(colors.get("selected_text", "#ffffff"), edge)
    return image


def style_strip(notebook: Notebook) -> None:
    if getattr(notebook, "_magic_tabs_closable", False):
        _apply_style(notebook, "Closable." + _STYLE, "ClosableMagicTabs.tab", {})
    else:
        _apply_style(notebook, _STYLE, "MagicTabs.tab", {})


def set_strip_colors(notebook: Notebook, colors: dict[str, str]) -> None:
    """Cache a separate set of ttk images per interpreter, theme and palette."""
    root = notebook._root()
    if not hasattr(root, "_magic_tabs_palettes"):
        root._magic_tabs_palettes = {}
    palettes = root._magic_tabs_palettes
    if not hasattr(notebook, "_magic_tabs_base_style"):
        notebook._magic_tabs_base_style = str(notebook.cget("style")) or _STYLE
    key = (notebook._magic_tabs_base_style, tuple(sorted(colors.items())),
           getattr(notebook, "_magic_tabs_scale", None), getattr(notebook, "_magic_tabs_font", None))
    token = palettes.setdefault(key, f"MagicTabsPalette{len(palettes)}")
    notebook._magic_tabs_colors = dict(colors)
    _apply_style(notebook, token + "." + notebook._magic_tabs_base_style, token + ".tab", colors)


def _apply_style(notebook: Notebook, name: str, element: str, colors: dict[str, str]) -> None:
    style = Style(notebook)
    # A style belongs to its interpreter and theme, and can outlive every pane.
    root = notebook._root()
    if element not in style.element_names():
        closable = getattr(notebook, "_magic_tabs_closable", False)
        active = colors.get("selected", "#193b60")
        images = (
            _face(notebook, colors.get("idle", "#dce5ef"), colors=colors),
            _face(notebook, colors.get("hover", "#bedbfa"), hover=True, colors=colors),
            _face(notebook, active, selected=True, colors=colors),
            _face(notebook, active, selected=True, focus=True, colors=colors),
        )
        if not hasattr(root, "_magic_tabs_images"):
            root._magic_tabs_images = {}
        root._magic_tabs_images[style.theme_use(), element] = images
        idle, hover, selected, focused = images
        style.element_create(element, "image", idle, ("selected", "focus", focused),
                             ("selected", selected), ("active", hover), border=_scaled(notebook, (17, 14, 24 if closable else 8, 13)),
                             padding=(0, 0, 0, 0), sticky="nswe")
        style.layout(name + ".Tab", [
            (element, {"sticky": "nswe", "children": [
                ("Notebook.padding", {"sticky": "nswe", "children": [
                    ("Notebook.label", {"sticky": "nswe"}),
                ]}),
            ]}),
        ])
        # ttk paints the gaps and unused strip with the notebook's own
        # background when the temporary animation canvas is hidden.
        if "canvas" in colors:
            style.configure(name, background=colors["canvas"])
        text = colors.get("text", "#1f3853")
        padding = _scaled(notebook, _CLOSE_PADDING if closable else _PADDING)
        style.configure(name + ".Tab", padding=padding, foreground=text)
        if hasattr(notebook, "_magic_tabs_font"):
            style.configure(name + ".Tab", font=notebook._magic_tabs_font)
        style.map(name + ".Tab", foreground=[("selected", colors.get("selected_text", "#ffffff")), ("!selected", text)])
    notebook.configure(style=name)


def style_scrollbar(scroll: Scrollbar, colors: dict[str, str]) -> None:
    """Scope colourable ttk elements to this palette, keeping native bindings."""
    if not {"canvas", "grip", "text", "selected", "selected_text"} <= colors.keys():
        scroll.configure(style="")
        return
    style = Style(scroll)
    prefix = "Pyrolyze.Vertical.Scrollbar"
    name = "Pyrolyze.Vertical.TScrollbar"
    if prefix + ".thumb" not in style.element_names():
        # The Vista theme ignores configured thumb and trough colours.
        for part in ("trough", "uparrow", "downarrow", "thumb"):
            style.element_create(prefix + "." + part, "from", "default", "Vertical.Scrollbar." + part)
        style.layout(name, [(prefix + ".trough", {"sticky": "nswe", "children": [
            (prefix + ".uparrow", {"side": "top", "sticky": "we"}),
            (prefix + ".downarrow", {"side": "bottom", "sticky": "we"}),
            (prefix + ".thumb", {"sticky": "nswe"}),
        ]})])
    track, thumb = colors["canvas"], colors["grip"]
    hover, pressed, ink = colors["text"], colors["selected"], colors["selected_text"]
    scoped = "Palette" + "-".join((track, thumb, hover, pressed, ink)) + "." + name
    if not style.configure(scoped):
        style.configure(scoped, troughcolor=track, background=thumb, arrowcolor=track,
                        borderwidth=0, relief="flat", troughrelief="flat", arrowsize=13, width=13)
        style.map(scoped, background=[("pressed", pressed), ("active", hover)],
                  arrowcolor=[("pressed", ink)])
    if scroll.cget("style") != scoped:
        scroll.configure(style=scoped)


def tab_widths(notebook: Notebook, pages: tuple[str, ...]) -> list[int]:
    font = tab_font(notebook)
    insets = _CLOSE_PADDING if getattr(notebook, "_magic_tabs_closable", False) else _PADDING
    insets = _scaled(notebook, insets)
    padding = insets[0] + insets[2]
    return [int(notebook.tk.call("font", "measure", font, notebook.tab(page, "text"))) + padding
            for page in pages]
