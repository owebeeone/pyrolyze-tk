"""Scoped ttk faces for draggable tabs. Notebook still owns input and text."""

from tkinter import PhotoImage
from tkinter.ttk import Notebook, Style

_STYLE = "MagicTabs.TNotebook"
_PADDING = (20, 4, 10, 5)


def _face(notebook: Notebook, fill: str, *, selected=False, focus=False) -> PhotoImage:
    # The centre stretches with the title. Keep the diagonal ends and grip fixed.
    image = PhotoImage(master=notebook, width=28, height=28)
    dot = "#adcdf0" if selected else "#607995"
    for y in range(28):
        left = 6 - y // 5
        right = 28 - y // 5
        image.put("#2688f2" if selected and y >= 25 else fill, to=(left, y, right, y + 1))
    for x in (10, 14):
        for y in (8, 12, 16):
            image.put(dot, to=(x, y, x + 2, y + 2))
    if focus:
        for edge in ((7, 2, 21, 3), (7, 22, 21, 23), (7, 2, 8, 23), (20, 2, 21, 23)):
            image.put("#ffffff", to=edge)
    return image


def style_strip(notebook: Notebook) -> None:
    style = Style(notebook)
    # A style belongs to its interpreter and theme, and can outlive every pane.
    root = notebook._root()
    if "MagicTabs.tab" not in style.element_names():
        images = (
            _face(notebook, "#dce5ef"), _face(notebook, "#bedbfa"),
            _face(notebook, "#193b60", selected=True),
            _face(notebook, "#193b60", selected=True, focus=True),
        )
        if not hasattr(root, "_magic_tabs_images"):
            root._magic_tabs_images = {}
        root._magic_tabs_images[style.theme_use()] = images
        idle, hover, selected, focused = images
        style.element_create("MagicTabs.tab", "image", idle, ("selected", "focus", focused),
                             ("selected", selected), ("active", hover), border=(17, 14, 8, 13),
                             padding=(0, 0, 0, 0), sticky="nswe")
        style.layout(_STYLE + ".Tab", [
            ("MagicTabs.tab", {"sticky": "nswe", "children": [
                ("Notebook.padding", {"sticky": "nswe", "children": [
                    ("Notebook.label", {"sticky": "nswe"}),
                ]}),
            ]}),
        ])
        style.configure(_STYLE + ".Tab", padding=_PADDING, foreground="#1f3853")
        style.map(_STYLE + ".Tab", foreground=[("selected", "#ffffff"), ("!selected", "#1f3853")])
    notebook.configure(style=_STYLE)


def tab_widths(notebook: Notebook, pages: tuple[str, ...]) -> list[int]:
    font = Style(notebook).lookup(_STYLE + ".Tab", "font") or "TkDefaultFont"
    padding = _PADDING[0] + _PADDING[2]
    return [int(notebook.tk.call("font", "measure", font, notebook.tab(page, "text"))) + padding
            for page in pages]
