"""Tk native windows for PyRolyze's portable window declarations."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from tkinter import Misc, PhotoImage, Toplevel, Widget
from typing import TYPE_CHECKING

from pyrolyze.backends.model import TypeRef, UiParamSpec, UiWidgetSpec
from pyrolyze.backends.windows import make_window_specs

if TYPE_CHECKING:
    from pyrolyze.backends.windows import WindowIconImages


class TkWindow(Toplevel):
    """A retained Tk toplevel belonging to one PyRolyze window tree."""

    def __init__(self, master: Misc | None = None) -> None:
        super().__init__(master)
        self.withdraw()
        self._width = 480
        self._height = 320
        self._min_width = 0
        self._min_height = 0
        self._shown = False
        self._closed = False
        self._center_on_show = False
        self._center_job: str | None = None
        self._windows: tuple[TkWindow, ...] = ()
        self._on_close_requested: Callable[[], None] | None = None
        self._icon_node: WindowIconImages | None = None
        self._own_icon: tuple[PhotoImage, ...] = ()
        self._inherited_icon: tuple[PhotoImage, ...] = ()
        self._icon: tuple[PhotoImage, ...] = ()
        self.protocol("WM_DELETE_WINDOW", self._request_close)

    def set_title(self, title: str) -> None:
        self.title(title)

    def set_width(self, width: int) -> None:
        self._width = width
        self.geometry(f"{self._width}x{self._height}")

    def set_height(self, height: int) -> None:
        self._height = height
        self.geometry(f"{self._width}x{self._height}")

    def set_min_width(self, width: int) -> None:
        self._min_width = width
        self.minsize(width, self._min_height)

    def set_min_height(self, height: int) -> None:
        self._min_height = height
        self.minsize(self._min_width, height)

    def set_center(self, center: bool) -> None:
        self._cancel_center_job()
        if center and self._shown:
            # Tk applies geometry changes at idle, including a resize from
            # the same render as the centering request.
            self._center_job = self.after_idle(self._center_visible_window)
        else:
            self._center_on_show = center

    def _center_visible_window(self) -> None:
        self._center_job = None
        if self._shown:
            self._center_on_screen(self.winfo_width(), self.winfo_height())

    def _center_on_screen(self, width: int, height: int) -> None:
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"+{x}+{y}")

    def _cancel_center_job(self) -> None:
        if self._center_job is not None:
            self.after_cancel(self._center_job)
            self._center_job = None

    def set_on_close_requested(self, callback: Callable[[], None] | None) -> None:
        self._on_close_requested = callback

    def _request_close(self) -> None:
        callback = self._on_close_requested
        if callback is not None:
            callback()
            return
        # Tk normally destroys a toplevel on close. Withdraw immediately to
        # keep the mounted tree valid until PyRolyze retires it.
        self._withdraw_tree()

    def _withdraw_tree(self) -> None:
        self._shown = False
        self._closed = True
        self.withdraw()
        for window in self._windows:
            window._withdraw_tree()

    def present(self) -> None:
        if self._shown or self._closed:
            return
        if self._center_on_show:
            self._center_on_screen(max(self._width, self._min_width), max(self._height, self._min_height))
            self._center_on_show = False
        self._shown = True
        self.deiconify()
        for window in self._windows:
            window.present()

    def sync_icon(self, icons: Sequence[WindowIconImages]) -> None:
        self._icon_node = icons[0] if icons else None
        self._own_icon = tuple(PhotoImage(master=self, file=path) for path in icons[0].images) if icons else ()
        self._show_icon()

    def detach_icon(self, icon: WindowIconImages) -> None:
        if self._icon_node is icon:
            self.sync_icon(())

    def _inherit_icon(self, icon: tuple[PhotoImage, ...]) -> None:
        self._inherited_icon = icon
        self._show_icon()

    def _show_icon(self) -> None:
        previous, self._icon = self._icon, self._own_icon or self._inherited_icon
        if self._icon:
            self.iconphoto(False, *self._icon)
        elif previous:
            self.iconbitmap("")
        self.event_generate("<<WindowIconChanged>>")
        for window in self._windows:
            window._inherit_icon(self._icon)

    def icon_image(self, size: int) -> PhotoImage | None:
        """Return the shown icon scaled to at most ``size`` pixels, or None."""
        if not self._icon:
            return None
        fitting = [image for image in self._icon if image.width() <= size]
        if fitting:
            return max(fitting, key=lambda image: image.width())
        image = min(self._icon, key=lambda image: image.width())
        return image.subsample(-(-image.width() // size))

    def sync_windows(self, windows: Sequence[TkWindow]) -> None:
        previous, self._windows = self._windows, tuple(windows)
        for window in self._windows:
            if window not in previous:
                window.transient(self)
                window._inherit_icon(self._icon)
                if self._shown:
                    window.present()

    def sync_content(self, children: Sequence[Widget]) -> None:
        for widget in children:
            widget.pack(fill="both", expand=True)

    def detach_content(self, widget: Widget) -> None:
        widget.pack_forget()

    def destroy(self) -> None:
        self._cancel_center_job()
        super().destroy()


def window_specs() -> dict[str, UiWidgetSpec]:
    return make_window_specs(
        TkWindow,
        Widget,
        constructor_params={"master": UiParamSpec("master", TypeRef("tkinter.Misc", Misc))},
    )
