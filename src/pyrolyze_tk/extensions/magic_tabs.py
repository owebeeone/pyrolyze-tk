#@pyrolyze
"""Tk notebook panes and owned floating windows for Magic Tabs."""

from functools import partial
from time import monotonic
from tkinter import Event
from tkinter.ttk import Frame, Notebook
from typing import Literal

from pyrolyze.api import use_grip
from pyrolyze.api import advertise_mount, keyed, mount, mount_key, pyrolyze, use_effect, use_memo
from pyrolyze.magic_tabs import Arrangement, Floating, Region, Rejected, TabId, Workbench
from pyrolyze.windows import Window
from pyrolyze.motion import Motion
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

from ._tab_docking import TkDocking


def _hold_content(workbench: Workbench, tab_id: TabId, frame: Frame) -> None:
    end = workbench.hold_presentation(tab_id)

    def destroyed(event: Event) -> None:
        # The engine has run native unmount handlers by the time Tk destroys
        # this frame. Destruction is synchronous even after mainloop returns.
        if event.widget is frame:
            end()

    frame.bind("<Destroy>", destroyed, add=True)


class _NotebookSelection:
    def __init__(self, workbench: Workbench, region_id: str, docking: TkDocking) -> None:
        self._workbench = workbench
        self._region_id = region_id
        self._docking = docking
        self._notebook: Notebook | None = None
        self._pages: dict[str, TabId] = {}
        self._wanted: TabId | None = None
        self._projection_job: str | None = None
        self._key_bindings: dict[str, str] = {}
        self._wheel_bindings: dict[str, str] = {}
        self._scroll_total = 0
        self._scroll_time = 0.0

    def attach_page(self, tab_id: TabId, frame: Frame) -> None:
        self._pages[str(frame)] = tab_id
        _hold_content(self._workbench, tab_id, frame)

    def detach_page(self, frame: Frame) -> None:
        self._pages.pop(str(frame), None)

    def mount(self, notebook: Notebook) -> None:
        self._notebook = notebook
        self._docking.attach(self._region_id, notebook, self._pages)
        notebook.bind("<Key-Left>", partial(self._on_cycle, -1), add=True)
        notebook.bind("<Key-Right>", partial(self._on_cycle, 1), add=True)
        # Bind to the containing window so children of a page participate too.
        # The nearest notebook owns the event, never a sibling or outer pane.
        window = notebook.winfo_toplevel()
        keys = {"<Control-Key-Tab>": 1, "<Control-Shift-Key-Tab>": -1}
        if notebook.tk.call("tk", "windowingsystem") == "x11":
            keys["<Control-Key-ISO_Left_Tab>"] = -1
        for sequence, step in keys.items():
            # Notebook class bindings run before the toplevel tag.
            notebook.bind(sequence, partial(self._on_cycle, step), add=True)
            self._key_bindings[sequence] = window.bind(sequence, partial(self._shortcut, step), add=True)
        self._bind_wheel(notebook)
        self.project(self._wanted)

    def unmount(self, notebook: Notebook) -> None:
        if self._notebook is notebook:
            self._cancel_projection()
            self._unbind_wheel(notebook)
            for sequence, token in self._key_bindings.items():
                notebook.winfo_toplevel().unbind(sequence, token)
            self._key_bindings.clear()
            self._docking.detach(self._region_id, notebook)
            self._notebook = None

    def _shortcut(self, step: int, event: Event) -> Literal["break"] | None:
        target = event.widget
        while target is not None and not isinstance(target, Notebook):
            target = getattr(target, "master", None)
        if target is None and self._workbench.tab_cycle_region() == self._region_id:
            target = self._notebook
        if target is None or target is not self._notebook or len(target.tabs()) < 2:
            return None
        result = self._on_cycle(step, event)
        if result:
            target.focus_set()
        return result

    def _bind_wheel(self, notebook: Notebook) -> None:
        # Handle scrolling before the class binding. Some Tk builds have none,
        # and native notebook cycling skips the tabs hidden by overflow.
        sequences = ["<MouseWheel>", "<Shift-MouseWheel>"]
        if notebook.tk.call("tk", "windowingsystem") == "x11":
            sequences.extend(("<Button-4>", "<Button-5>"))
        if notebook.tk.call("info", "commands", "tk::PreciseScrollDeltas"):
            sequences.append("<TouchpadScroll>")
        for sequence in sequences:
            callback = partial(self._wheel, sequence)
            self._wheel_bindings[sequence] = notebook.bind(sequence, callback, add=True)

    def _unbind_wheel(self, notebook: Notebook) -> None:
        for sequence, binding in self._wheel_bindings.items():
            notebook.unbind(sequence, binding)
        self._wheel_bindings.clear()
        self._scroll_total = 0

    def _wheel(self, sequence: str, event: Event) -> Literal["break"] | None:
        notebook = self._notebook
        if notebook is None or not notebook.select():
            return None
        # Include blank space on either side of centred tabs. Events on page
        # children never pass through this widget-specific binding.
        page = notebook.nametowidget(notebook.select())
        if not (0 <= event.x < notebook.winfo_width() and 0 <= event.y < page.winfo_y()):
            return "break"
        if sequence == "<TouchpadScroll>":
            dx, dy = notebook.tk.call("tk::PreciseScrollDeltas", event.delta)
            delta = dx if abs(dx) > abs(dy) else dy
            now = monotonic()
            if now - self._scroll_time > 0.25 or delta * self._scroll_total < 0:
                self._scroll_total = 0
            self._scroll_time = now
            self._scroll_total += delta
            if abs(self._scroll_total) < 32:
                return "break"
            self._scroll_total = 0
            direction = 1 if delta > 0 else -1
        elif sequence in ("<Button-4>", "<Button-5>"):
            direction = -1 if event.num == 4 else 1
        elif event.delta:
            direction = -1 if event.delta > 0 else 1
        else:
            return "break"
        return self._on_cycle(direction, event, wrap=False)

    def _activate(self, page: str) -> bool:
        tab_id = self._pages.get(page)
        if tab_id is None:
            return False
        result = self._workbench.select(tab_id, from_region=self._region_id)
        return not isinstance(result, Rejected)

    def _on_cycle(self, direction: int, _event: Event, *, wrap: bool = True) -> Literal["break"] | None:
        notebook = self._notebook
        if notebook is None or not notebook.select():
            return None
        pages = notebook.tabs()
        current = notebook.index("current")
        for offset in range(1, len(pages)):
            index = current + direction * offset
            if not wrap and not 0 <= index < len(pages):
                break
            page = pages[index % len(pages)]
            if notebook.tab(page, "state") != "disabled":
                if self._activate(page):
                    if notebook.tab(page, "state") == "hidden":
                        notebook.tab(page, state="normal")
                    notebook.select(page)
                break
        return "break"

    def project(self, selected: TabId | None) -> None:
        self._wanted = selected
        self._cancel_projection()
        notebook = self._notebook
        if notebook is not None and selected is not None:
            self._projection_job = notebook.after_idle(self._apply_selection)

    def _cancel_projection(self) -> None:
        if self._notebook is not None and self._projection_job is not None:
            self._notebook.after_cancel(self._projection_job)
            self._projection_job = None

    def _apply_selection(self) -> None:
        self._projection_job = None
        notebook = self._notebook
        selected = self._wanted
        if notebook is None or selected is None:
            return
        region = next((region for region in self._workbench.presentation.regions if region.id == self._region_id), None)
        if region is None or region.selected != selected:
            return
        for page in notebook.tabs():
            if self._pages.get(page) == selected:
                notebook.select(page)
                return


@pyrolyze
def _Pane(workbench: Workbench, region: Region, docking: TkDocking) -> None:
    selection = use_memo(lambda: _NotebookSelection(workbench, region.id, docking), deps=(workbench, region.id, docking))
    use_effect(lambda: selection.project(region.selected), deps=(selection, region.tabs, region.selected))
    # TkDocking places the notebook itself to reserve the chooser row.
    with Tk.CTtkFrame(motion=Motion.OFF):
        with mount(Tk.mounts.pack(fill="both", expand=True)):
            with Tk.CNotebook(on_mount=selection.mount, on_unmount=selection.unmount):
                for tab in keyed(region.tabs, key=lambda tab: tab.id):
                    with mount(Tk.mounts.tab(text=tab.title)):
                        with Tk.CTtkFrame(motion=Motion.OFF, on_mount=partial(selection.attach_page, tab.id),
                                          on_unmount=selection.detach_page):
                            advertise_mount(tab.mount_name, target=Tk.mounts.pack(fill="both", expand=True), expose=True)


@pyrolyze
def DockedTabs(workbench: Workbench, arrangement: Arrangement) -> None:
    """Compose the workbench's docked notebooks side by side."""
    docking = use_memo(lambda: TkDocking(workbench), deps=(workbench,))
    use_effect(lambda: docking.project(arrangement), deps=(docking, arrangement))
    with Tk.CTtkFrame(motion=Motion.OFF, on_mount=docking.mount, on_unmount=docking.unmount):
        for region in keyed(arrangement.regions, key=lambda region: region.id):
            with mount(Tk.mounts.pack(side="left", fill="both", expand=True)):
                with _Pane(workbench, region, docking):
                    for tab in keyed(region.tabs, key=lambda tab: tab.id):
                        advertise_mount(tab.mount_name, target=mount_key(tab.mount_name), expose=True)


def _request_close(workbench: Workbench, host: Floating) -> None:
    workbench.request_window_close(host)


@pyrolyze
def FloatingTab(workbench: Workbench, host: Floating) -> None:
    """Render one floating host alongside the app's FloatingOutlet registration.

    Key the outlet loop by the Floating object. The content still uses the
    logical tab ID, and only the current host can request close or re-docking.
    """
    state = use_grip(workbench._presentation_ref())
    tab = state.current_tab(host)
    with Window(tab.title, on_close_requested=partial(_request_close, workbench, host)):
        with Tk.CTtkFrame(motion=Motion.OFF, on_mount=partial(_hold_content, workbench, tab.id)):
            advertise_mount(tab.mount_name, target=Tk.mounts.pack(fill="both", expand=True), expose=True)
