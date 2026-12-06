"""Native tkinter host for generated tkinter UI libraries."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Sequence

from pyrolyze.api import UIElement
from pyrolyze_tk.engine import MountedWidgetNode, TkinterWidgetEngine
from pyrolyze_tk.generated_library import TkinterUiLibrary


# Define ``::tk::ScalingPct`` when the Tcl/Tk build lacks it, before ``loadtk``
# runs the Tk library scripts.
_TK_SCALING_SHIM = """
namespace eval ::tk {}
if {[llength [info commands ::tk::ScalingPct]] == 0} {
    proc ::tk::ScalingPct {} { return 100 }
}
"""


def _create_tk_root(tk: Any | None = None) -> Any:
    """Create a withdrawn ``Tk`` root with the scaling shim installed."""
    if tk is None:
        import tkinter as tk
    root = tk.Tk(useTk=False)
    try:
        root.tk.eval(_TK_SCALING_SHIM)
        root.loadtk()
        root.withdraw()
        return root
    except Exception:
        try:
            root.destroy()
        except Exception:
            pass
        raise


@dataclass(slots=True)
class NativeTkinterHost:
    root: Any
    engine: TkinterWidgetEngine
    root_node: MountedWidgetNode | None = None
    root_widget: Any | None = None
    _shown: bool = False

    def show(self) -> None:
        self.root.deiconify()
        self._shown = True

    def run(self) -> int:
        self.show()
        self.root.mainloop()
        return 0

    def close(self) -> None:
        """Unmount the mounted tree, then destroy the Tk root.

        ``on_unmount`` handlers run while their widgets still exist. Handler
        errors are raised after the root is destroyed.
        """
        if self.root is None:
            return
        root_node = self.root_node
        self.root_node = None
        self.root_widget = None
        self._shown = False
        try:
            if root_node is not None:
                self.engine.unmount(root_node)
        finally:
            try:
                self.root.destroy()
            except Exception:
                pass


def create_host(title: str = "PyRolyze tkinter") -> NativeTkinterHost:
    try:
        import tkinter as tk
    except ModuleNotFoundError as error:
        if error.name not in {"tkinter", "_tkinter"}:
            raise
        raise RuntimeError("Pyrolyze Tk requires Python with Tcl/Tk support") from error

    root = _create_tk_root(tk)
    root.title(title)
    return NativeTkinterHost(
        root=root,
        engine=TkinterWidgetEngine(TkinterUiLibrary.WIDGET_SPECS),
    )


def _with_host_master(host: NativeTkinterHost, element: UIElement) -> UIElement:
    """Parent the root element on ``host.root`` unless the author chose a master.

    Without this the widget is created against ``tkinter._default_root``, i.e.
    whichever ``Tk()`` exists first, so a second host renders into another window.
    """
    if "master" in element.props:
        return element
    return replace(element, props={**element.props, "master": host.root})


def reconcile_window_content(
    host: NativeTkinterHost,
    elements: Sequence[UIElement],
) -> MountedWidgetNode:
    if len(elements) != 1:
        raise ValueError(
            "pyrolyze_tk.native_host requires exactly one root UIElement; "
            f"received {len(elements)}"
        )
    element = _with_host_master(host, elements[0])
    previous_widget = host.root_widget
    if host.root_node is None:
        host.root_node = host.engine.mount(
            element,
            slot_id=element.slot_id,
            call_site_id=element.call_site_id,
        )
    else:
        host.engine.update(
            host.root_node,
            element,
            slot_id=element.slot_id,
            call_site_id=element.call_site_id,
        )
    host.root_widget = host.root_node.widget
    if previous_widget is not None and previous_widget is not host.root_widget:
        try:
            if previous_widget.winfo_manager() == "pack":
                previous_widget.pack_forget()
        except Exception:
            pass
    if host.root_widget is not None:
        if host.root_widget.winfo_manager() != "pack":
            host.root_widget.pack(fill="both", expand=True)
        else:
            host.root_widget.pack_configure(fill="both", expand=True)
    if host._shown:
        host.root.deiconify()
    return host.root_node


__all__ = ["NativeTkinterHost", "create_host", "reconcile_window_content"]
