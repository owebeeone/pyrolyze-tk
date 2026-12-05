"""Manual learnings for the tkinter backend extraction pipeline."""

from __future__ import annotations

from frozendict import frozendict

from pyrolyze.backends.model import (
    AccessorKind,
    EventPayloadPolicy,
    MountReplayKind,
    PropMode,
    TypeRef,
    UiEventLearning,
    UiMountParamLearning,
    UiMountPointLearning,
    UiPropLearning,
    UiPropSpec,
    UiWidgetLearning,
)


def _hidden_props(*names: str) -> frozendict[str, UiPropLearning]:
    return frozendict({name: UiPropLearning(public=False) for name in names})


_VALUE_WIDGETS = "pyrolyze_tk.value_widgets"


def _value_prop(name: str, annotation: str, accessor: str) -> frozendict[str, UiPropSpec]:
    """A plain value prop applied through ``set_<accessor>`` / ``get_<accessor>`` on a value widget."""
    return frozendict(
        {
            name: UiPropSpec(
                name=name,
                annotation=TypeRef(annotation),
                mode=PropMode.CREATE_UPDATE,
                setter_kind=AccessorKind.METHOD,
                setter_name=f"set_{accessor}",
                getter_kind=AccessorKind.METHOD,
                getter_name=f"get_{accessor}",
            )
        }
    )


_TEXT_VALUE = _value_prop("text", "str", "text")


LEARNINGS: frozendict[str, UiWidgetLearning] = frozendict(
    {
        "tkinter:Button": UiWidgetLearning(
            prop_learnings=_hidden_props("master", "cnf", "command"),
            event_learnings=frozendict(
                {
                    "on_command": UiEventLearning(
                        signal_name="command",
                        payload_policy=EventPayloadPolicy.NONE,
                    )
                }
            ),
        ),
        "tkinter.ttk:Button": UiWidgetLearning(
            prop_learnings=_hidden_props("master", "command"),
            event_learnings=frozendict(
                {
                    "on_command": UiEventLearning(
                        signal_name="command",
                        payload_policy=EventPayloadPolicy.NONE,
                    )
                }
            ),
        ),
        "tkinter:Entry": UiWidgetLearning(
            prop_learnings=_hidden_props("master", "cnf"),
            event_learnings=frozendict(
                {
                    "on_key_release": UiEventLearning(
                        signal_name="bind:<KeyRelease>",
                        payload_policy=EventPayloadPolicy.FIRST_ARG,
                    )
                }
            ),
        ),
        "tkinter.ttk:Entry": UiWidgetLearning(
            mounted_type_name=f"{_VALUE_WIDGETS}.ValueEntry",
            extra_props=_TEXT_VALUE,
            prop_learnings=_hidden_props("master", "widget"),
            event_learnings=frozendict(
                {
                    "on_key_release": UiEventLearning(
                        signal_name="bind:<KeyRelease>",
                        payload_policy=EventPayloadPolicy.FIRST_ARG,
                    )
                }
            ),
        ),
        "tkinter:Frame": UiWidgetLearning(
            prop_learnings=_hidden_props("master", "cnf"),
            mount_point_learnings=frozendict(
                {
                    "pack": UiMountPointLearning(
                        default_child=True,
                        default_attach_rank=0,
                        append_method_name="pack",
                        replay_kind=MountReplayKind.NONE,
                        prefer_sync=True,
                    )
                }
            ),
        ),
        "tkinter.ttk:Frame": UiWidgetLearning(
            prop_learnings=_hidden_props("master"),
            mount_point_learnings=frozendict(
                {
                    "pack": UiMountPointLearning(
                        default_child=True,
                        default_attach_rank=0,
                        append_method_name="pack",
                        replay_kind=MountReplayKind.NONE,
                        prefer_sync=True,
                    )
                }
            ),
        ),
        "tkinter:Menu": UiWidgetLearning(
            prop_learnings=_hidden_props("master", "cnf"),
        ),
        "tkinter:PanedWindow": UiWidgetLearning(
            prop_learnings=_hidden_props("master", "cnf"),
            mount_point_learnings=frozendict(
                {
                    "pane": UiMountPointLearning(
                        default_child=True,
                        default_attach_rank=0,
                        append_method_name="add",
                        replay_kind=MountReplayKind.INDEX,
                    )
                }
            ),
        ),
        "tkinter.ttk:Combobox": UiWidgetLearning(
            mounted_type_name=f"{_VALUE_WIDGETS}.ValueCombobox",
            extra_props=_TEXT_VALUE,
        ),
        "tkinter:Spinbox": UiWidgetLearning(
            mounted_type_name=f"{_VALUE_WIDGETS}.ValueSpinbox",
            extra_props=_TEXT_VALUE,
        ),
        "tkinter:Text": UiWidgetLearning(
            mounted_type_name=f"{_VALUE_WIDGETS}.ValueText",
            extra_props=_TEXT_VALUE,
        ),
        "tkinter.ttk:Checkbutton": UiWidgetLearning(
            mounted_type_name=f"{_VALUE_WIDGETS}.ValueCheckbutton",
            # The value widget owns the variable; ``checked`` replaces these.
            prop_learnings=_hidden_props("variable", "onvalue", "offvalue"),
            extra_props=_value_prop("checked", "bool", "checked"),
        ),
        # Without tkinter.tix the class name no longer collides; keep the
        # published public name (TK-1).
        "tkinter.scrolledtext:ScrolledText": UiWidgetLearning(
            public_name="CScrolledtextScrolledText",
        ),
        "tkinter.ttk:Radiobutton": UiWidgetLearning(
            mounted_type_name=f"{_VALUE_WIDGETS}.ValueRadiobutton",
            # ``variable`` and ``value`` stay public: an author variable groups buttons.
            extra_props=_value_prop("checked", "bool", "checked"),
        ),
        "tkinter.ttk:Notebook": UiWidgetLearning(
            mounted_type_name="pyrolyze_tk.indexed_widgets.IndexedNotebook",
            prop_learnings=_hidden_props("master"),
            mount_point_learnings=frozendict(
                {
                    "tab": UiMountPointLearning(
                        default_child=True,
                        default_attach_rank=0,
                        # Tab title, passed to ``add``/``insert`` as a tab option.
                        param_learnings=frozendict(
                            {
                                "text": UiMountParamLearning(
                                    annotation=TypeRef("str | None"),
                                    default_repr="None",
                                )
                            }
                        ),
                    )
                }
            ),
        ),
        "tkinter.ttk:Panedwindow": UiWidgetLearning(
            mounted_type_name="pyrolyze_tk.indexed_widgets.IndexedPanedwindow",
            prop_learnings=_hidden_props("master"),
        ),
    }
)
