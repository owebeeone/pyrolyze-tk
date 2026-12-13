"""Tk notebook input, drop outlines and responsive pane placement."""

from dataclasses import dataclass, field, replace
from functools import partial
from tkinter import Event, Frame, Label, Listbox, TclError, Toplevel
from tkinter.ttk import Button, Notebook, Scrollbar

from pyrolyze.magic_tabs import Arrangement, PaneBounds, Rejected, TabId, Workbench, tab_choice_labels
from pyrolyze.magic_tabs.splitters import Splitters
from pyrolyze.magic_tabs.drag import DockDrag, DragFeedback, DropCue, PaneHit, TabHit, contains, cue_strokes

from ._tab_strip import style_strip, tab_widths
from ._tab_motion import Strip
from pyrolyze_tk import motion


def _bounds(widget) -> PaneBounds:
    return widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_width(), widget.winfo_height()


def _overlaps(first: PaneBounds, second: PaneBounds) -> bool:
    x, y, width, height = first
    left, top, w, h = second
    return x < left + w and left < x + width and y < top + h and top < y + height


def _native_index(notebook: Notebook, x: int, y: int) -> int | None:
    try:
        return Notebook.index(notebook, f"@{x},{y}")
    except TclError:
        return None


def _index(notebook: Notebook, x: int, y: int) -> int | None:
    try:
        return notebook.index(f"@{x},{y}")
    except TclError:
        return None


@dataclass(slots=True)
class _Pane:
    notebook: Notebook
    pages: dict[str, TabId]
    button: Button
    popup: Frame
    choices: Listbox
    scrollbar: Scrollbar | None = None
    choice_ids: tuple[TabId, ...] = ()
    bindings: dict[str, str] = field(default_factory=dict)
    strip: Strip | None = None


class TkDocking:
    def __init__(self, workbench: Workbench) -> None:
        self.workbench = workbench
        self._splitters = Splitters(workbench)
        self._handles: list[Frame] = []
        self._root: Frame | None = None
        self._panes: dict[str, _Pane] = {}
        self._layout_job: str | None = None
        self._configure_binding: str | None = None
        self._map_binding: str | None = None
        self._outside_binding: str | None = None
        self._press: tuple[DockDrag, Notebook, tuple[int, int]] | None = None
        self._dragging = False
        self._pending: DropCue | None = None
        self._painted: DropCue | None = None
        self._markers: list[Frame] = []
        self._guides: list[Label] = []
        self._hovered: PaneHit | None = None
        self._exposed: set[Frame] = set()

    def mount(self, root: Frame) -> None:
        self._root = root
        root.configure(width=320, height=160)
        root.pack_propagate(False)
        self._configure_binding = root.bind("<Configure>", self._schedule, add=True)
        # Configure can precede mapping on Windows. Measure the first visible
        # strip even when the host already has its final size.
        self._map_binding = root.bind("<Map>", self._schedule, add=True)
        self._outside_binding = root.winfo_toplevel().bind("<ButtonPress-1>", self._outside_press, add=True)
        self._schedule()

    def unmount(self, root: Frame) -> None:
        if self._root is root:
            self.cancel()
            if self._layout_job is not None:
                root.after_cancel(self._layout_job)
                self._layout_job = None
            if self._configure_binding is not None:
                root.unbind("<Configure>", self._configure_binding)
            if self._map_binding is not None:
                root.unbind("<Map>", self._map_binding)
                self._map_binding = None
            if self._outside_binding is not None:
                root.winfo_toplevel().unbind("<ButtonPress-1>", self._outside_binding)
                self._outside_binding = None
            for handle in self._handles:
                handle.destroy()
            self._handles.clear()
            self._root = None

    def attach(self, region: str, notebook: Notebook, pages: dict[str, TabId]) -> None:
        if region in self._panes:
            self.cancel()
        style_strip(notebook)
        button = Button(notebook.master, text="Tabs ▾", command=partial(self._open_chooser, region))
        # A sibling of the panes can cover a narrow split without depending on
        # window-manager placement or activation of a second native window.
        popup = Frame(notebook.master.master, class_="MagicTabsChooser")
        choices = Listbox(popup, exportselection=False, activestyle="dotbox", takefocus=True)
        choices.pack(fill="both", expand=True)
        pane = _Pane(notebook, pages, button, popup, choices)
        self._panes[region] = pane
        owner = motion.state(notebook)
        if owner:
            pane.strip = Strip(owner, pages, lambda: self._measure(region, pane, _bounds(notebook.master)))
        for sequence, callback in (
            ("<ButtonPress-1>", partial(self._begin, region)), ("<B1-Motion>", self._motion),
            ("<ButtonRelease-1>", self._release), ("<Escape>", self._escape),
            ("<Motion>", self._tab_cursor), ("<Leave>", self._tab_cursor),
            ("<Unmap>", self._cancel_event), ("<FocusOut>", self._cancel_event),
        ):
            pane.bindings[sequence] = notebook.bind(sequence, callback, add=True)
        button.bind("<ButtonPress-1>", partial(self._toggle_press, region), add=True)
        choices.bind("<Map>", self._focus_choices, add=True)
        choices.bind("<<ListboxSelect>>", partial(self._peek, region), add=True)
        choices.bind("<Motion>", partial(self._hover, region), add=True)
        choices.bind("<Leave>", partial(self._restore_selection, region), add=True)
        choices.bind("<Return>", partial(self._choose, region), add=True)
        choices.bind("<ButtonRelease-1>", partial(self._choose, region), add=True)
        choices.bind("<Escape>", partial(self._dismiss, region, focus_trigger=True), add=True)
        choices.bind("<FocusOut>", partial(self._dismiss, region), add=True)
        self._schedule()

    @staticmethod
    def _tab_cursor(event: Event) -> None:
        notebook = event.widget
        cursor = "hand2" if _index(notebook, event.x, event.y) is not None else ""
        if str(notebook.cget("cursor")) != cursor:
            notebook.configure(cursor=cursor)

    def detach(self, region: str, notebook: Notebook) -> None:
        pane = self._panes.get(region)
        if pane is not None and pane.notebook is notebook:
            self.cancel()
            for sequence, binding in pane.bindings.items():
                notebook.unbind(sequence, binding)
            if pane.strip:
                pane.strip.close()
            pane.popup.destroy()
            pane.button.destroy()
            del self._panes[region]

    def project(self, arrangement: Arrangement) -> None:
        if self._press is not None and self._press[0].arrangement is not arrangement:
            self.cancel()
        for region, pane in self._panes.items():
            if pane.popup.winfo_ismapped():
                self._dismiss(region)
        self._schedule()

    def _schedule(self, event: Event | None = None) -> None:
        if event is not None:
            self.cancel()
            for region, pane in self._panes.items():
                if pane.popup.winfo_ismapped():
                    self._dismiss(region)
        if self._root is not None and self._layout_job is None:
            self._layout_job = self._root.after_idle(self._layout)

    def _layout(self) -> None:
        self._layout_job = None
        root = self._root
        if root is None or not root.winfo_ismapped():
            return
        width, height = root.winfo_width(), root.winfo_height()
        self.workbench.report_extent(width, height)
        state = self.workbench.presentation
        bounds = self._splitters.layout((0, 0, width, height))
        self._place_handles(root)
        for region in state.regions:
            pane = self._panes.get(region.id)
            if pane is None:
                continue
            x, y, w, h = bounds[region.id]
            pane.notebook.master.place(x=x, y=y, width=w, height=h)
            top = pane.button.winfo_reqheight() if len(region.tabs) > 1 else 0
            crowded = region.selected is not None and self._fit_tabs(pane, region.selected, w)
            if top:
                label = f"Tabs ({len(region.tabs)})"
                if crowded and w >= 150:
                    selected = next(text for tab, text in zip(region.tabs, tab_choice_labels(region.tabs), strict=True)
                                    if tab.id == region.selected)
                    label += "  ·  " + self._shorten(pane.button, selected, w - 116)
                pane.button.configure(text=label + " ▾")
                pane.button.place(relx=1, anchor="ne", width=min(w, pane.button.winfo_reqwidth()))
            else:
                pane.button.place_forget()
            pane.notebook.place(x=0, y=top, relwidth=1, relheight=1, height=-top)
            if pane.strip:
                pane.strip.schedule()

    @staticmethod
    def _shorten(widget, label: str, width: int) -> str:
        """Keep both the beginning and any distinguishing suffix in view."""
        def fits(text: str) -> bool:
            return int(widget.tk.call("font", "measure", "TkDefaultFont", text)) <= width

        if fits(label):
            return label
        size = min(len(label), width // 4)
        while size > 0:
            size -= 1
            text = label[:(size + 1) // 2] + "…" + label[len(label) - size // 2:]
            if fits(text):
                return text
        return "…"

    @staticmethod
    def _fit_tabs(pane: _Pane, selected: TabId, width: int) -> bool:
        """Tk has no scrolling tab strip. Keep a contiguous range around the selection."""
        notebook = pane.notebook
        pages = notebook.tabs()
        index = next((i for i, page in enumerate(pages) if pane.pages.get(page) == selected), None)
        if index is None:
            return False
        sizes = tab_widths(notebook, pages)
        first = last = index
        # Aqua centres the strip and reserves insets on both sides.
        margin = min(64, 8 * len(pages)) if notebook.tk.call("tk", "windowingsystem") == "aqua" else 8
        room = width - sizes[index] - margin
        while room > 0:
            left = first > 0 and sizes[first - 1] <= room
            right = last + 1 < len(pages) and sizes[last + 1] <= room
            if left and (not right or index - first <= last - index):
                first -= 1
                room -= sizes[first]
            elif right:
                last += 1
                room -= sizes[last]
            else:
                break

        # A page hidden by overflow retains its ID, widget and GRIP state.
        for i in range(first, last + 1):
            if notebook.tab(pages[i], "state") == "hidden":
                notebook.tab(pages[i], state="normal")
        if notebook.select() != pages[index]:
            notebook.select(pages[index])
        for page in pages[:first] + pages[last + 1:]:
            if notebook.tab(page, "state") == "normal":
                notebook.hide(page)
        return first > 0 or last < len(pages) - 1

    def _place_handles(self, root: Frame) -> None:
        dividers = self._splitters.handles
        while len(self._handles) > len(dividers):
            self._handles.pop().destroy()
        for index, divider in enumerate(dividers):
            if index == len(self._handles):
                handle = Frame(root, class_="MagicTabsSplitter", background="#a2a4aa", takefocus=False)
                self._handles.append(handle)
                handle.bind("<ButtonPress-1>", partial(self._start_resize, index))
                handle.bind("<B1-Motion>", self._resize)
                handle.bind("<ButtonRelease-1>", self._finish_resize)
                handle.bind("<Escape>", self._cancel_resize)
                handle.bind("<FocusOut>", self._cancel_resize)
                handle.bind("<Unmap>", self._cancel_resize)
                handle.bind("<Enter>", lambda event: event.widget.configure(background="#4285dc"))
                handle.bind("<Leave>", lambda event: event.widget.configure(background="#a2a4aa"))
            handle = self._handles[index]
            x, y, w, h = divider.bounds
            handle.configure(cursor="sb_v_double_arrow" if divider.vertical else "sb_h_double_arrow")
            handle.place(x=x, y=y, width=w, height=h)
            handle.lift()

    def _start_resize(self, index: int, event: Event) -> str:
        self.cancel()
        event.widget.focus_set()
        self._splitters.begin(index, (event.x_root, event.y_root))
        return "break"

    def _resize(self, event: Event) -> str:
        self._splitters.move((event.x_root, event.y_root))
        self._schedule()
        return "break"

    def _finish_resize(self, event: Event) -> str:
        self._resize(event)
        self._splitters.release()
        return "break"

    def _cancel_resize(self, event: Event) -> None:
        if self._splitters.active:
            self._splitters.cancel()
            self._schedule()

    def _begin(self, region: str, event: Event) -> str | None:
        self.cancel()
        pane = self._panes[region]
        notebook = pane.notebook
        index = _index(notebook, event.x, event.y)
        if index is None:
            return "break" if pane.strip and pane.strip.moves else None
        page = notebook.tabs()[index]
        tab_id = pane.pages.get(page)
        if tab_id is None or notebook.tab(page, "state") != "normal":
            return "break"
        notebook.focus_set()
        for item in self._panes.values():
            if item.strip:
                item.strip.pause(True)
        self._press = (DockDrag(self.workbench, region, tab_id), notebook, (event.x_root, event.y_root))
        return "break"

    def _motion(self, event: Event) -> str | None:
        if self._press is None:
            return None
        drag, _, start = self._press
        point = event.x_root, event.y_root
        if self._dragging or abs(point[0] - start[0]) + abs(point[1] - start[1]) >= 6:
            self._dragging = True
            cue = self._resolve(drag, point)
            self._show(cue)
            if self._root is not None:
                self._show_guides(drag.feedback(self._hovered, point, _bounds(self._root), cue))
        return "break"

    def _release(self, event: Event) -> str | None:
        if self._press is None:
            return None
        drag, notebook, _ = self._press
        if self._dragging:
            painted = self._painted
            current = self._resolve(drag, (event.x_root, event.y_root))
            eligible = painted is not None and self._strokes_exposed(painted)
            self.cancel()
            drag.release(painted if eligible else None, current)
        else:
            self.cancel()
            index = _index(notebook, event.x, event.y)
            if index is not None:
                page = notebook.tabs()[index]
                if self._panes[drag.source].pages.get(page) == drag.tab_id:
                    self._select(drag.source, drag.tab_id)
        return "break"

    def _cancel_event(self, event: Event) -> None:
        if self._press is not None and event.widget is self._press[1]:
            self.cancel()

    def _escape(self, _event: Event) -> str | None:
        if self._press is not None:
            self.cancel()
            return "break"
        return None

    def cancel(self) -> None:
        if self._press:
            for pane in self._panes.values():
                if pane.strip:
                    pane.strip.pause(False)
        self._splitters.cancel()
        self._press = None
        self._dragging = False
        self._show(None)
        self._show_guides(None)
        self._hovered = None

    def _resolve(self, drag: DockDrag, point: tuple[int, int]) -> DropCue | None:
        self._hovered = None
        root = self._root
        if root is None:
            return None
        try:
            hit = self._hit(root, point)
        except (KeyError, TclError):
            return None
        ancestors = set()
        while hit is not None and hit is not root:
            ancestors.add(hit)
            hit = hit.master
        if hit is None:
            return None
        for region, pane in self._panes.items():
            holder = pane.notebook.master
            if holder not in ancestors:
                continue
            measured = self._measure(region, pane, _bounds(holder))
            if measured and pane.strip:
                measured = pane.strip.drop_hit(measured, point)
            if measured is None or (measured.strip is not None and contains(measured.strip, point)
                                    and pane.notebook not in ancestors):
                return None
            self._hovered = measured
            cue = drag.resolve(measured, point)
            if cue and cue.incoming is None and measured.strip:
                # Windows ttk can start the first header at x=0. Keep the
                # insertion stroke inside the strip before checking ancestors.
                x, y, w, h = cue.marker
                left, _, width, _ = measured.strip
                cue = replace(cue, marker=(max(left, min(x, left+width-w)), y, w, h))
            return cue if cue is not None and self._cue_visible(cue, holder) else None
        return None

    def _hit(self, root: Frame, point: tuple[int, int]):
        hit = root.winfo_containing(*point)
        if hit not in self._markers and hit not in self._guides:
            return hit
        # Inspect the native stack beneath our overlays without unmapping them or running events.
        order = root.winfo_children()
        markers = set(self._markers + self._guides)
        for marker in markers:
            marker.lower()
        try:
            return root.winfo_containing(*point)
        finally:
            for index, widget in enumerate(order):
                if widget in markers:
                    if index:
                        widget.lift(order[index - 1])
                    else:
                        widget.lower()

    @staticmethod
    def _cue_visible(cue: DropCue, widget: Frame) -> bool:
        rectangles = cue_strokes(cue)
        toplevel = widget.winfo_toplevel()
        while widget is not None:
            left, top, w, h = _bounds(widget)
            if not widget.winfo_ismapped() or not all(
                left <= x and x + width <= left + w and top <= y and y + height <= top + h
                for x, y, width, height in rectangles
            ):
                return False
            if widget is toplevel:
                return True
            widget = widget.master
        return False

    def _strokes_exposed(self, cue: DropCue) -> bool:
        rectangles = cue_strokes(cue)
        if len(rectangles) != len(self._markers):
            return False
        for marker, rect in zip(self._markers, rectangles, strict=True):
            if not marker.winfo_viewable() or _bounds(marker) != rect:
                return False
            widget = marker
            while widget is not marker.winfo_toplevel():
                parent = widget.master
                siblings = parent.winfo_children()
                if any(above.winfo_viewable() and _overlaps(rect, _bounds(above))
                       for above in siblings[siblings.index(widget) + 1:]
                       if above not in self._guides and not isinstance(above, Toplevel)):
                    return False
                widget = parent
        return True

    @staticmethod
    def _measure(region: str, pane: _Pane, bounds: PaneBounds) -> PaneHit | None:
        notebook = pane.notebook
        pages = notebook.tabs()
        if any(page not in pane.pages for page in pages):
            return None
        attached = tuple(pane.pages[page] for page in pages)
        if not attached:
            return PaneHit(region, bounds, attached_ids=attached)
        x_root, y_root, width, height = _bounds(notebook)
        sample = next(((x, y) for y in range(0, min(height, 48), 3) for x in range(3, width, 8)
                       if _native_index(notebook, x, y) is not None), None)
        if sample is None:
            return PaneHit(region, bounds, attached_ids=attached)
        x, y = sample
        first_y = next((row for row in range(y + 1) if _native_index(notebook, x, row) is not None), y)
        last_y = next((row for row in range(y + 1, height) if _native_index(notebook, x, row) is None), height)
        spans: dict[int, tuple[int, int]] = {}
        for column in range(width):
            index = _native_index(notebook, column, (first_y + last_y - 1) // 2)
            if index is not None:
                start, _ = spans.get(index, (column, column))
                spans[index] = start, column + 1
        tabs = tuple(TabHit(tab_id, (x_root + start, y_root + first_y, end - start, last_y - first_y))
                     for index, tab_id in enumerate(attached) if index in spans
                     for start, end in (spans[index],))
        strip = (x_root, y_root + first_y, width, last_y - first_y)
        return PaneHit(region, bounds, tabs, strip, len(tabs) > 1 and tabs[0].bounds[0] > tabs[-1].bounds[0], attached)

    def _show_guides(self, feedback: DragFeedback | None) -> None:
        root = self._root
        labels = (*feedback.zones, feedback.badge) if feedback else ()
        while len(self._guides) > len(labels):
            self._guides.pop().destroy()
        if root is None or feedback is None:
            return
        for index, label in enumerate(labels):
            if index == len(self._guides):
                self._guides.append(Label(root, takefocus=False, borderwidth=0, padx=0, pady=0,
                                          font=("TkDefaultFont", -12, "bold")))
            widget = self._guides[index]
            badge = label is feedback.badge
            active = label is feedback.active
            widget.configure(text=label.text, highlightthickness=2 if active else 1,
                             highlightbackground="#ffffff" if badge or active else "#2471c9",
                             background="#142943" if badge else "#075fc6" if active else "#eef6ff",
                             foreground="#ffffff" if badge or active else "#123d73")
            x, y, width, height = label.bounds
            widget.place(x=x - root.winfo_rootx(), y=y - root.winfo_rooty(), width=width, height=height)
            if self._markers and self._painted is None:
                # First let Tk deliver a complete Expose for each required stroke.
                widget.lower(self._markers[0])
            else:
                widget.lift()

    def _show(self, cue: DropCue | None) -> None:
        if cue == self._pending:
            return
        self._pending = cue
        self._painted = None
        for marker in self._markers:
            marker.destroy()
        self._markers.clear()
        self._exposed.clear()
        root = self._root
        if root is None or cue is None:
            return
        for x, y, width, height in cue_strokes(cue):
            marker = Frame(root, bg="#4385e0", takefocus=False, borderwidth=0)
            self._markers.append(marker)
            marker.bind("<Expose>", partial(self._observe_stroke, cue), add=True)
            marker.place(x=x - root.winfo_rootx(), y=y - root.winfo_rooty(), width=width, height=height)
            marker.lift()
        root.after_idle(lambda: root.after_idle(self._shown, cue))

    def _observe_stroke(self, cue: DropCue, event: Event) -> None:
        marker = event.widget
        if (self._painted is None and cue is self._pending and marker in self._markers and event.x == event.y == 0
                and event.width == marker.winfo_width() and event.height == marker.winfo_height()):
            self._exposed.add(marker)
            if len(self._exposed) == len(self._markers) and self._root is not None:
                self._root.after_idle(self._shown, cue)

    def _shown(self, cue: DropCue) -> None:
        if self._painted is not None:
            return
        pane = self._panes.get(cue.pane.region)
        if (self._root is not None and cue is self._pending and pane is not None
                and len(self._exposed) == len(self._markers)
                and self._cue_visible(cue, pane.notebook.master)
                and self._strokes_exposed(cue)):
            self._painted = cue
            # Compose the text over the divider as in the other adapters.
            # Foreign siblings still invalidate a drop even beneath a label.
            for guide in self._guides:
                guide.lift()

    def _select(self, region: str, tab_id: TabId) -> bool:
        pane = self._panes.get(region)
        if pane is None or isinstance(self.workbench.select(tab_id, from_region=region), Rejected):
            return False
        self._show_page(pane, tab_id)
        return True

    @staticmethod
    def _show_page(pane: _Pane, tab_id: TabId) -> None:
        TkDocking._fit_tabs(pane, tab_id, pane.notebook.master.winfo_width())

    @staticmethod
    def _focus_choices(event: Event) -> None:
        choices = event.widget
        choices.see("active")
        choices.focus_set()

    def _toggle_press(self, region: str, _event: Event) -> str | None:
        # The native button takes focus on press, which would dismiss the list
        # before its release command could tell that it was already open.
        if self._panes[region].popup.winfo_ismapped():
            return self._dismiss(region, focus_trigger=True)
        return None

    def _outside_press(self, event: Event) -> None:
        for region, pane in self._panes.items():
            if pane.popup.winfo_ismapped() and event.widget not in (
                pane.button, pane.popup, pane.choices, pane.scrollbar,
            ):
                self._dismiss(region)

    def _open_chooser(self, region: str) -> None:
        pane = self._panes[region]
        root = self._root
        state = next((item for item in self.workbench.presentation.regions if item.id == region), None)
        if root is None or state is None or not state.tabs:
            return
        if pane.popup.winfo_ismapped():
            self._dismiss(region, focus_trigger=True)
            return
        choices = pane.choices
        labels = tab_choice_labels(state.tabs)
        pane.choice_ids = tuple(tab.id for tab in state.tabs)
        choices.delete(0, "end")
        x, y, width, height = _bounds(root)
        for tab, label in zip(state.tabs, labels, strict=True):
            text = self._shorten(choices, label, min(width - 46, 420))
            choices.insert("end", ("✓ " if tab.id == state.selected else "") + text)
        selected = pane.choice_ids.index(state.selected) if state.selected in pane.choice_ids else 0
        choices.selection_set(selected)
        choices.activate(selected)
        choices.configure(width=min(max(map(len, labels)) + 3, 54), height=min(len(labels), 10))
        scroll = len(labels) > 10 or choices.winfo_reqheight() > height
        if scroll:
            if pane.scrollbar is None:
                pane.scrollbar = Scrollbar(pane.popup, command=choices.yview, takefocus=False)
                choices.configure(yscrollcommand=pane.scrollbar.set)
            pane.scrollbar.pack(side="right", fill="y", before=choices)
        elif pane.scrollbar is not None:
            pane.scrollbar.pack_forget()
        gutter = pane.scrollbar.winfo_reqwidth() if pane.scrollbar is not None and scroll else 0
        w, h = min(width, choices.winfo_reqwidth() + gutter), min(height, choices.winfo_reqheight())
        popup_x = min(pane.button.winfo_rootx() - x, width - w)
        below = pane.button.winfo_rooty() - y + pane.button.winfo_height()
        pane.popup.place(x=popup_x, y=min(below, height - h), width=w, height=h)
        pane.popup.lift()

    def _hover(self, region: str, event: Event) -> None:
        pane = self._panes[region]
        choices = pane.choices
        index = choices.nearest(event.y)
        choices.selection_clear(0, "end")
        choices.selection_set(index)
        choices.activate(index)
        self._peek(region, event)

    def _peek(self, region: str, _event: Event) -> None:
        pane = self._panes.get(region)
        if pane is not None and pane.popup.winfo_ismapped():
            selected = pane.choices.curselection()
            if selected and selected[0] < len(pane.choice_ids):
                self._show_page(pane, pane.choice_ids[selected[0]])

    def _choose(self, region: str, _event: Event) -> str:
        pane = self._panes.get(region)
        if pane is not None:
            selected = pane.choices.curselection()
            if selected and selected[0] < len(pane.choice_ids) and self._select(region, pane.choice_ids[selected[0]]):
                self._dismiss(region)
                pane.notebook.focus_set()
                return "break"
        return self._dismiss(region)

    def _dismiss(self, region: str, _event: Event | None = None, *, focus_trigger: bool = False) -> str:
        pane = self._panes.get(region)
        if pane is not None:
            pane.popup.place_forget()
            self._restore_selection(region)
            if focus_trigger:
                pane.button.focus_set()
        return "break"

    def _restore_selection(self, region: str, _event: Event | None = None) -> None:
        pane = self._panes.get(region)
        state = next((item for item in self.workbench.presentation.regions if item.id == region), None)
        if pane is not None and state is not None and state.selected is not None:
            self._show_page(pane, state.selected)
