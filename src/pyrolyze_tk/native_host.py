"""Native tkinter host for generated tkinter UI libraries."""

from __future__ import annotations

from collections import ChainMap
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from queue import Empty, SimpleQueue
import sys
import threading
from typing import Any, Sequence

from pyrolyze.api import ComponentMetadata, UIElement
from pyrolyze.backends.mountable_engine import MountedMountableNode
from pyrolyze.runtime import AppContextStore, DirectRenderContext, RenderContext, dirtyof, is_direct_mode
from pyrolyze_tk.engine import WINDOW_KIND, WINDOW_ROOT_KIND, MountedWidgetNode, TkinterWidgetEngine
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
    _root_is_empty: bool = False
    _closed: bool = False

    @property
    def windows(self) -> tuple[Any, ...]:
        node = self.root_node
        if node is not None:
            if node.spec.kind == WINDOW_ROOT_KIND:
                return node.widget.windows
            if node.spec.kind == WINDOW_KIND:
                return (node.widget,)
        return ()

    def show(self) -> None:
        self._shown = True
        if self._root_is_empty:
            return
        node = self.root_node
        if node is not None:
            if node.spec.kind == WINDOW_ROOT_KIND:
                self.root.withdraw()
                node.widget.show()
                return
            if node.spec.kind == WINDOW_KIND:
                self.root.withdraw()
                node.widget.present()
                return
        self.root.deiconify()

    def _clear_application_root(self) -> None:
        self.root_node = None
        self.root_widget = None
        self._root_is_empty = True
        self.root.withdraw()

    def run(self) -> int:
        self.show()
        self.root.mainloop()
        return 0

    def close(self) -> None:
        """Unmount the mounted tree, then destroy the Tk root.

        ``on_unmount`` handlers run while their widgets still exist. Handler
        errors are raised after the root is destroyed.
        """
        if self.root is None or self._closed:
            return
        self._closed = True
        root_node = self.root_node
        self.root_node = None
        self.root_widget = None
        self._shown = False
        self._root_is_empty = False
        try:
            if root_node is not None:
                self.engine.unmount(root_node)
        finally:
            # ttk schedules ThemeChanged at idle. Tk roots on this thread
            # share an event queue, so a replacement host could otherwise
            # dispatch it against a destroyed application. Leave timers alone.
            try:
                self.root.update_idletasks()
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

    specs = TkinterUiLibrary.WIDGET_SPECS
    if WINDOW_KIND is not None:
        from .windows import window_specs

        specs = ChainMap(window_specs(), specs)

    root = _create_tk_root(tk)
    root.title(title)
    return NativeTkinterHost(
        root=root,
        engine=TkinterWidgetEngine(
            specs,
            default_root_master=root,
        ),
    )


def _with_host_master(host: NativeTkinterHost, element: UIElement) -> UIElement:
    """Parent the root element on ``host.root`` unless the author chose a master.

    Without this the widget is created against ``tkinter._default_root``, i.e.
    whichever ``Tk()`` exists first, so a second host renders into another window.
    """
    if element.kind == WINDOW_ROOT_KIND or "master" in element.props:
        return element
    return replace(element, props={**element.props, "master": host.root})


def _attach_root_widget(host: NativeTkinterHost, previous_widget: Any | None) -> None:
    node = host.root_node
    assert node is not None
    host._root_is_empty = False
    host.root_widget = None if node.spec.kind == WINDOW_ROOT_KIND else node.widget
    if previous_widget is not None and previous_widget is not host.root_widget:
        try:
            if previous_widget.winfo_manager() == "pack":
                previous_widget.pack_forget()
        except Exception:
            pass
    if host.root_widget is not None and node.spec.kind != WINDOW_KIND:
        if host.root_widget.winfo_manager() != "pack":
            host.root_widget.pack(fill="both", expand=True)
        else:
            host.root_widget.pack_configure(fill="both", expand=True)
    # Deiconifying an already visible Tk root on Windows steals focus from
    # the current child on every transactional render.
    if host._shown and (node.spec.kind in (WINDOW_KIND, WINDOW_ROOT_KIND)
                        or previous_widget is not host.root_widget or not host.root.winfo_viewable()):
        host.show()


def _sync_direct_root(host: NativeTkinterHost, mounted: MountedMountableNode) -> None:
    previous_widget = host.root_widget
    if host.root_node is None:
        host.root_node = host.engine._to_widget_node(mounted)
    else:
        host.engine._sync_widget_node(host.root_node, mounted)
    _attach_root_widget(host, previous_widget)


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
    _attach_root_widget(host, previous_widget)
    return host.root_node


@dataclass(slots=True, eq=False)
class TkRoot:
    """One mounted root component: its Tk host, render context, and flushes."""

    host: NativeTkinterHost
    context: RenderContext | DirectRenderContext
    closed: bool = False
    _allow_empty_root: bool = field(default=False, init=False)
    _flush_depth: int = field(default=0, init=False, repr=False)
    _ui_thread_id: int = field(default_factory=threading.get_ident, init=False, repr=False)
    _pending: SimpleQueue[Callable[[], None]] = field(default_factory=SimpleQueue, init=False, repr=False)
    _drain_scheduled: bool = field(default=False, init=False, repr=False)
    _drain_job: str | None = field(default=None, init=False, repr=False)
    _poll_job: str | None = field(default=None, init=False, repr=False)

    @property
    def _is_direct(self) -> bool:
        return isinstance(self.context, DirectRenderContext)

    @property
    def widget(self) -> Any | None:
        return self.host.root_widget

    @property
    def windows(self) -> tuple[Any, ...]:
        """The native top-level windows declared by this root."""
        return self.host.windows

    def reconcile(self) -> None:
        if self._is_direct:
            return
        assert isinstance(self.context, RenderContext)
        elements = self.context.committed_ui()
        if self._allow_empty_root and not elements:
            previous = self.host.root_node
            if previous is not None:
                self.host._clear_application_root()
                self.host.engine.unmount(previous)
            return
        reconcile_window_content(self.host, elements)

    def _start_poll(self) -> None:
        if not self.closed and self._poll_job is None:
            self._poll_job = self.host.root.after(16, self._poll)

    def _poll(self) -> None:
        self._poll_job = None
        if self.closed:
            return
        try:
            self.drain()
        finally:
            # Re-arm whatever happened, so later posts from other threads are delivered.
            if not self.closed:
                self._poll_job = self.host.root.after(16, self._poll)

    def _run_flush(self, flush: Callable[[], None]) -> None:
        if self.closed:
            return
        self._flush_depth += 1
        try:
            flush()
        finally:
            self._flush_depth -= 1
            if self.closed and self._flush_depth == 0:
                self._retire()
        if not self.closed and not self._is_direct:
            self.reconcile()

    def drain(self) -> None:
        """Run queued flushes in posting order on the Tk thread.

        A flush that raises is reported through Tk's
        ``report_callback_exception`` and the drain continues, so one failing
        update does not stall or reorder the ones queued after it.
        """
        self._drain_scheduled = False
        self._drain_job = None
        for _ in range(64):
            if self.closed:
                return
            try:
                flush = self._pending.get_nowait()
            except Empty:
                break
            try:
                self._run_flush(flush)
            except Exception:
                self._report_flush_exception()

    def _report_flush_exception(self) -> None:
        report = getattr(self.host.root, "report_callback_exception", None)
        if callable(report):
            report(*sys.exc_info())
        else:
            raise

    def post_flush(self, flush: Callable[[], None]) -> None:
        if self.closed:
            return
        self._pending.put(flush)
        if threading.get_ident() == self._ui_thread_id and not self._drain_scheduled:
            self._drain_scheduled = True
            try:
                self._drain_job = self.host.root.after(0, self.drain)
            except Exception:
                self._drain_scheduled = False
                self._drain_job = None

    def close(self) -> None:
        """Retire the mounted tree, close app contexts, and destroy the Tk root."""
        if self.closed:
            return
        self.closed = True
        if self._flush_depth:
            return
        self._retire()

    def _retire(self) -> None:
        for job in (self._drain_job, self._poll_job):
            if job is not None:
                try:
                    self.host.root.after_cancel(job)
                except Exception:
                    pass
        self._drain_job = None
        self._poll_job = None
        self._drain_scheduled = False
        try:
            self.context.unmount()
        finally:
            if self._is_direct:
                # DirectRenderContext.unmount() owns native teardown; clear
                # host.root_node so host.close() only destroys the Tk root.
                self.host.root_node = None
                self.host.root_widget = None
            try:
                self.context.close_app_contexts()
            finally:
                self.host.close()


def _configure_authored_mounts(store: AppContextStore, engine: Any) -> None:
    try:
        from pyrolyze.runtime.authored_mounts import AUTHORED_MOUNT_ENGINE, AUTHORED_MOUNT_ROOT_LIMIT
    except ModuleNotFoundError as error:
        if error.name != "pyrolyze.runtime.authored_mounts":
            raise
        return
    store.provide(AUTHORED_MOUNT_ENGINE, engine)
    store.provide(AUTHORED_MOUNT_ROOT_LIMIT, 1)


def mount_root(
    component: Any,
    *args: Any,
    title: str = "PyRolyze tkinter",
    configure_store: Callable[[AppContextStore], None] | None = None,
    allow_empty_root: bool = False,
) -> TkRoot:
    """Mount ``component(*args)`` as a root in a new native Tk host.

    Set ``allow_empty_root=True`` to permit an empty render after the initial
    mount. Tk keeps its event loop available for later updates until the app
    explicitly closes or quits.
    """
    meta = getattr(component, "_pyrolyze_meta", None)
    if not isinstance(meta, ComponentMetadata) or meta._func is None:
        raise RuntimeError(
            f"component {getattr(component, '__name__', repr(component))} "
            "was not compiled by PyRolyze"
        )
    direct = is_direct_mode()
    empty_root_key = None
    if allow_empty_root:
        try:
            from pyrolyze.runtime.authored_mounts import ON_APPLICATION_ROOT_EMPTIED as empty_root_key
        except ImportError as error:
            raise RuntimeError("allow_empty_root requires a Pyrolyze runtime with empty root support") from error
    host = create_host(title=title)
    store = AppContextStore(host_app=host.root)
    _configure_authored_mounts(store, host.engine._engine)
    if configure_store is not None:
        configure_store(store)
    from pyrolyze.motion import MOTION_POLICY, _validate_policy
    host.engine._engine.motion_policy = _validate_policy(store.get(MOTION_POLICY))
    if direct:
        context = DirectRenderContext(
            engine=host.engine._engine,
            app_context_store=store,
            on_root_replaced=lambda replaced: _sync_direct_root(host, replaced),
        )
        root = TkRoot(host=host, context=context)
        context.set_flush_poster(root.post_flush)
        # A native fault retires the context; close the root with it.
        context.set_on_retired(root.close)
        try:
            mounted = context.mount(component, *args)
            _sync_direct_root(host, mounted)
            if empty_root_key is not None:
                store.provide(empty_root_key, host._clear_application_root)
            host.root.protocol("WM_DELETE_WINDOW", root.close)
            root._start_poll()
        except BaseException:
            root.close()
            raise
        return root

    context_tx = RenderContext(app_context_store=store)
    root = TkRoot(host=host, context=context_tx)
    context_tx.set_flush_poster(root.post_flush)
    try:
        # The root's arguments never change after mounting. Mark them clean so a
        # re-render skips children whose inputs come only from those arguments;
        # an empty dirty state would treat every argument as changed.
        root_dirty_state = dirtyof(**{name: False for name in meta.param_names})
        context_tx.mount(lambda: meta._func(context_tx, root_dirty_state, *args))
        root.reconcile()
        if empty_root_key is not None:
            store.provide(empty_root_key, host._clear_application_root)
            root._allow_empty_root = True
        host.root.protocol("WM_DELETE_WINDOW", root.close)
        root._start_poll()
    except BaseException:
        root.close()
        raise
    return root


__all__ = [
    "NativeTkinterHost",
    "TkRoot",
    "create_host",
    "mount_root",
    "reconcile_window_content",
]
