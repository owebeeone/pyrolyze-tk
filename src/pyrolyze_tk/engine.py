"""tkinter adapter over the generic spec-driven mountable engine."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Callable, Mapping

from pyrolyze.api import MISSING, UIElement
from pyrolyze.motion import MotionPolicy, _Binding
from pyrolyze.backends.model import UiPropSpec
from . import motion
from pyrolyze.backends.model import AccessorKind, MountPointSpec, MountState, UiEventSpec, UiWidgetSpec
from pyrolyze.backends.mountable_engine import MountableEngine, MountedMountableNode, MountableNodeKey

try:
    from pyrolyze.backends.windows import WINDOW_KIND, WINDOW_ROOT_KIND
except ModuleNotFoundError as error:
    if error.name != "pyrolyze.backends.windows":
        raise
    # Legacy view roots also run with core versions predating the window API.
    WINDOW_KIND = WINDOW_ROOT_KIND = None


@dataclass(frozen=True, slots=True)
class WidgetNodeKey:
    slot_id: Any | None
    call_site_id: int | str | None
    kind: str


@dataclass(slots=True)
class MountedWidgetNode:
    key: WidgetNodeKey
    element: UIElement
    spec: UiWidgetSpec
    widget: Any
    effective_props: dict[str, Any] = field(default_factory=dict)
    _mountable_node: MountedMountableNode | None = field(default=None, repr=False)


class _TkinterMountableEngine(MountableEngine):
    def __init__(
        self,
        widget_specs: Mapping[str, UiWidgetSpec],
        *,
        default_root_master: Any | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(widget_specs, **kwargs)
        self._default_root_master = default_root_master
        self.motion_policy = MotionPolicy()

    def _apply_mount_props(self, mountable: object, spec: UiWidgetSpec,
                           effective_props: Mapping[str, Any]) -> None:
        if "motion" in spec.props and "motion" not in effective_props:
            motion.bind(mountable, self.motion_policy, MISSING)
        super()._apply_mount_props(mountable, spec, effective_props)

    def _apply_props(self, mountable: object, pending: list[tuple[UiPropSpec, Any]]) -> None:
        for prop, value in pending:
            if prop.name == "motion":
                motion.bind(mountable, self.motion_policy, value)
        controller = motion.state(mountable)
        if controller:
            pending = [(p, v) for p, v in pending if p.name != "motion"
                       and not (p.name in ("bg", "background") and controller.colour(v))]
        super()._apply_props(mountable, pending)
        if controller and isinstance(mountable, motion.Buttons):
            for prop, value in pending:
                if prop.name in ("fg", "foreground", "style"):
                    controller.original = str(value) or mountable.winfo_class()
                    if prop.name == "style":
                        controller.highlight = f"Motion{id(controller)}.{controller.original}"
                    if controller.amount:
                        controller.paint(controller.amount)
                if prop.name == "state" and str(value) == "disabled":
                    controller.pulse = None
                    controller.paint(0.)
        parent = getattr(mountable, "_motion_parent", None)
        if parent and pending:
            parent.request()

    def direct_patch_props(self, node: MountedMountableNode, kind: str,
                           next_props: Mapping[str, Any]) -> bool:
        if "motion" in node.effective_props and next_props.get("motion", MISSING) is MISSING:
            next_props = {**next_props, "motion": _Binding(MISSING)}
        return super().direct_patch_props(node, kind, next_props)

    def _update_node(self, node: MountedMountableNode, element: UIElement, *,
                     slot_id: Any | None, call_site_id: int | str | None) -> MountedMountableNode:
        if (node.spec.kind == element.kind and "motion" in node.effective_props
                and element.props.get("motion", MISSING) is MISSING):
            element = replace(element, props={**element.props, "motion": _Binding(MISSING)})
        return super()._update_node(node, element, slot_id=slot_id, call_site_id=call_site_id)

    @staticmethod
    def _geometry_managers(states: Mapping[tuple[object, ...], MountState]) -> set[str]:
        return {
            state.mount_point.name
            for state in states.values()
            if state.objects and state.mount_point.name in ("pack", "grid")
        }

    def _validate_planned_host(
        self, spec: UiWidgetSpec, states: Mapping[tuple[object, ...], MountState]
    ) -> None:
        if len(self._geometry_managers(states)) > 1:
            raise ValueError(f"{spec.kind} cannot use both pack and grid for its children")

    def _apply_child_mount_states(
        self,
        parent: object,
        child_nodes: list[MountedMountableNode],
        mount_states: Mapping[tuple[object, ...], MountState],
        old_mount_states: Mapping[tuple[object, ...], MountState] | None,
    ) -> None:
        controller = motion.state(parent)
        layout = controller.layout if controller else None
        original = mount_states
        if layout:
            if old_mount_states:
                old_mount_states = layout.proxy(old_mount_states)
            mount_states = layout.proxy(mount_states)
        if old_mount_states:
            previous = self._geometry_managers(old_mount_states)
            next_managers = self._geometry_managers(mount_states)
            if previous and next_managers and previous.isdisjoint(next_managers):
                # Moving the same child to the next geometry manager still
                # requires forgetting its attachment to the previous manager.
                retained = {
                    key: state for key, state in old_mount_states.items()
                    if state.mount_point.name not in previous
                }
                super()._apply_child_mount_states(parent, child_nodes, retained, old_mount_states)
                old_mount_states = retained
        super()._apply_child_mount_states(parent, child_nodes, mount_states, old_mount_states)
        if layout:
            layout.prune(original)

    def direct_create_node(
        self,
        kind: str,
        props: Mapping[str, Any],
        *,
        slot_id: Any,
        call_site_id: int | str | None = None,
        parent: object | None = None,
        mount_point: MountPointSpec | None = None,
        fire_on_mount: bool = True,
    ) -> MountedMountableNode:
        if "master" not in props:
            spec = self._spec_for(kind)
            if "master" in spec.constructor_params:
                master = parent
                if master is None or (kind == WINDOW_KIND and not _is_window(master)):
                    master = self._default_root_master
                if master is not None:
                    props = {**props, "master": master}
        return super().direct_create_node(
            kind,
            props,
            slot_id=slot_id,
            call_site_id=call_site_id,
            parent=parent,
            mount_point=mount_point,
            fire_on_mount=fire_on_mount,
        )

    def _with_implicit_parent_constructor_props(
        self,
        element: UIElement,
        *,
        parent: object,
        mount_point: MountPointSpec,
    ) -> UIElement:
        if "master" not in element.props and "master" in self._spec_for(element.kind).constructor_params:
            if element.kind == WINDOW_KIND:
                master = parent if _is_window(parent) else self._default_root_master
                return replace(element, props={**element.props, "master": master})
            if mount_point.name == "tab":
                from tkinter.ttk import Notebook

                if isinstance(parent, Notebook):
                    # Notebook add/insert is outside the pack/grid parent handling.
                    return replace(element, props={**element.props, "master": parent})
            if (
                WINDOW_KIND is not None
                and mount_point.sync_method_name == "sync_content"
                and _is_window(parent)
            ):
                return replace(element, props={**element.props, "master": parent})
        return super()._with_implicit_parent_constructor_props(
            element, parent=parent, mount_point=mount_point
        )


class TkinterWidgetEngine:
    def __init__(
        self,
        widget_specs: Mapping[str, UiWidgetSpec],
        *,
        default_root_master: Any | None = None,
    ):
        self._engine = _TkinterMountableEngine(
            widget_specs,
            default_root_master=default_root_master,
            read_current_prop_value=self._read_current_prop_value,
            connect_event_signal=self._connect_event_signal,
            dispose_mountable=_dispose_widget,
        )
        self._widget_types = self._engine._mountable_types

    def mount(
        self,
        element: UIElement,
        *,
        slot_id: Any | None = None,
        call_site_id: int | str | None = None,
    ) -> MountedWidgetNode:
        mounted = self._engine.mount(element, slot_id=slot_id, call_site_id=call_site_id)
        return self._to_widget_node(mounted)

    def update(
        self,
        node: MountedWidgetNode,
        element: UIElement,
        *,
        slot_id: Any | None = None,
        call_site_id: int | str | None = None,
    ) -> MountedWidgetNode:
        if node._mountable_node is None:
            raise ValueError("MountedWidgetNode is missing its underlying mountable node")
        mounted = self._engine.update(
            node._mountable_node,
            element,
            slot_id=slot_id,
            call_site_id=call_site_id,
        )
        self._sync_widget_node(node, mounted)
        return node

    def unmount(self, node: MountedWidgetNode) -> None:
        """Run the subtree's ``on_unmount`` handlers, then dispose its widgets."""
        if node._mountable_node is None:
            raise ValueError("MountedWidgetNode is missing its underlying mountable node")
        self._engine.unmount(node._mountable_node)

    def _to_widget_node(self, mounted: MountedMountableNode) -> MountedWidgetNode:
        return MountedWidgetNode(
            key=WidgetNodeKey(
                slot_id=mounted.key.slot_id,
                call_site_id=mounted.key.call_site_id,
                kind=mounted.key.kind,
            ),
            element=mounted.element,
            spec=mounted.spec,
            widget=mounted.mountable,
            effective_props=dict(mounted.effective_props),
            _mountable_node=mounted,
        )

    def _sync_widget_node(
        self,
        node: MountedWidgetNode,
        mounted: MountedMountableNode,
    ) -> None:
        node.key = WidgetNodeKey(
            slot_id=mounted.key.slot_id,
            call_site_id=mounted.key.call_site_id,
            kind=mounted.key.kind,
        )
        node.element = mounted.element
        node.spec = mounted.spec
        node.widget = mounted.mountable
        node.effective_props = dict(mounted.effective_props)
        node._mountable_node = mounted

    def _read_current_prop_value(
        self,
        mountable: object,
        spec: UiWidgetSpec,
        prop_name: str,
    ) -> Any:
        prop = spec.props.get(prop_name)
        if prop is None or prop.getter_kind is None:
            return MISSING
        if prop.getter_kind is AccessorKind.TK_CONFIG:
            getter_name = prop.getter_name or "cget"
            # Keyword options are spelled ``from_`` in Python; Tk reads them as ``from``.
            return getattr(mountable, getter_name)(prop.name.removesuffix("_"))
        if prop.getter_kind is AccessorKind.PYTHON_PROPERTY:
            return getattr(mountable, prop.getter_name or prop.name, MISSING)
        if prop.getter_kind is AccessorKind.METHOD:
            if prop.getter_name is None:
                return MISSING
            return getattr(mountable, prop.getter_name)()
        return MISSING

    def _connect_event_signal(
        self,
        mountable: object,
        event_spec: UiEventSpec,
        callback: Callable[..., None],
    ) -> None:
        signal_name = event_spec.signal_name
        if signal_name == "command":
            configure = getattr(mountable, "configure", None)
            if not callable(configure):
                raise AttributeError(
                    f"{type(mountable).__name__} has no configure(...) for command event hookup"
                )
            configure(command=callback)
            return
        if signal_name.startswith("bind:"):
            bind = getattr(mountable, "bind", None)
            if not callable(bind):
                raise AttributeError(
                    f"{type(mountable).__name__} has no bind(...) for event hookup"
                )
            bind(signal_name.partition(":")[2], callback)
            return
        raise AttributeError(
            f"{type(mountable).__name__} has no supported tkinter event hookup for {signal_name!r}"
        )


def _is_window(parent: object) -> bool:
    from .windows import TkWindow

    return isinstance(parent, TkWindow)


def _dispose_widget(widget: object) -> None:
    controller = motion.state(widget)
    if controller:
        controller.close()
    destroy = getattr(widget, "destroy", None)
    if callable(destroy):
        try:
            destroy()
        except Exception as exc:
            # Closing a Tk window destroys child widgets before teardown runs;
            # treat already-destroyed widgets as idempotently disposed.
            if type(exc).__name__ != "TclError":
                raise


__all__ = ["MountedWidgetNode", "TkinterWidgetEngine", "WidgetNodeKey"]
