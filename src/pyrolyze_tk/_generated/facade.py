"""Generated lazy native facade; definitions load by indexed group."""
from __future__ import annotations
from typing import Any, ClassVar
from collections.abc import Mapping
from frozendict import frozendict
from pyrolyze.api import MountSelector, UIElement, ui_interface
from pyrolyze.backends.model import UiInterface, UiInterfaceEntry, UiWidgetSpec
from pyrolyze.backends.lazy_library import LazyLibraryCatalog, LazyUiLibraryMeta
from .index import ENTRIES, GENERATION
from pyrolyze.backends.generated_package import admit_generated_package
admit_generated_package(__file__, GENERATION)

@ui_interface
class TkinterUiLibrary(metaclass=LazyUiLibraryMeta):
    ROOT_MODULE: ClassVar[str] = 'tkinter'
    _lazy_catalog = LazyLibraryCatalog(__package__, GENERATION, ENTRIES)
    def __getattr__(self, name: str) -> Any:
        return getattr(type(self), name)
    WIDGET_SPECS: ClassVar[Mapping[str, UiWidgetSpec]] = _lazy_catalog
    UI_INTERFACE = UiInterface(name='TkinterUiLibrary', owner=None, entries=frozendict({
            "CCanvas": UiInterfaceEntry(public_name="CCanvas", kind="Canvas"),
            "CCombobox": UiInterfaceEntry(public_name="CCombobox", kind="Combobox"),
            "CDialog": UiInterfaceEntry(public_name="CDialog", kind="Dialog"),
            "CLabeledScale": UiInterfaceEntry(public_name="CLabeledScale", kind="LabeledScale"),
            "CLabelframe": UiInterfaceEntry(public_name="CLabelframe", kind="Labelframe"),
            "CListbox": UiInterfaceEntry(public_name="CListbox", kind="Listbox"),
            "CMenu": UiInterfaceEntry(public_name="CMenu", kind="Menu"),
            "CMessage": UiInterfaceEntry(public_name="CMessage", kind="Message"),
            "CNotebook": UiInterfaceEntry(public_name="CNotebook", kind="Notebook"),
            "CPanedwindow": UiInterfaceEntry(public_name="CPanedwindow", kind="Panedwindow"),
            "CProgressbar": UiInterfaceEntry(public_name="CProgressbar", kind="Progressbar"),
            "CSeparator": UiInterfaceEntry(public_name="CSeparator", kind="Separator"),
            "CSizegrip": UiInterfaceEntry(public_name="CSizegrip", kind="Sizegrip"),
            "CText": UiInterfaceEntry(public_name="CText", kind="Text"),
            "CTreeview": UiInterfaceEntry(public_name="CTreeview", kind="Treeview"),
            "CScrolledtextScrolledText": UiInterfaceEntry(public_name="CScrolledtextScrolledText", kind="scrolledtext_ScrolledText"),
            "CButton": UiInterfaceEntry(public_name="CButton", kind="tkinter_Button"),
            "CCheckbutton": UiInterfaceEntry(public_name="CCheckbutton", kind="tkinter_Checkbutton"),
            "CEntry": UiInterfaceEntry(public_name="CEntry", kind="tkinter_Entry"),
            "CFrame": UiInterfaceEntry(public_name="CFrame", kind="tkinter_Frame"),
            "CLabel": UiInterfaceEntry(public_name="CLabel", kind="tkinter_Label"),
            "CLabelFrame": UiInterfaceEntry(public_name="CLabelFrame", kind="tkinter_LabelFrame"),
            "CMenubutton": UiInterfaceEntry(public_name="CMenubutton", kind="tkinter_Menubutton"),
            "COptionMenu": UiInterfaceEntry(public_name="COptionMenu", kind="tkinter_OptionMenu"),
            "CPanedWindow": UiInterfaceEntry(public_name="CPanedWindow", kind="tkinter_PanedWindow"),
            "CRadiobutton": UiInterfaceEntry(public_name="CRadiobutton", kind="tkinter_Radiobutton"),
            "CScale": UiInterfaceEntry(public_name="CScale", kind="tkinter_Scale"),
            "CScrollbar": UiInterfaceEntry(public_name="CScrollbar", kind="tkinter_Scrollbar"),
            "CSpinbox": UiInterfaceEntry(public_name="CSpinbox", kind="tkinter_Spinbox"),
            "CTtkButton": UiInterfaceEntry(public_name="CTtkButton", kind="ttk_Button"),
            "CTtkCheckbutton": UiInterfaceEntry(public_name="CTtkCheckbutton", kind="ttk_Checkbutton"),
            "CTtkEntry": UiInterfaceEntry(public_name="CTtkEntry", kind="ttk_Entry"),
            "CTtkFrame": UiInterfaceEntry(public_name="CTtkFrame", kind="ttk_Frame"),
            "CTtkLabel": UiInterfaceEntry(public_name="CTtkLabel", kind="ttk_Label"),
            "CTtkMenubutton": UiInterfaceEntry(public_name="CTtkMenubutton", kind="ttk_Menubutton"),
            "CTtkOptionMenu": UiInterfaceEntry(public_name="CTtkOptionMenu", kind="ttk_OptionMenu"),
            "CTtkRadiobutton": UiInterfaceEntry(public_name="CTtkRadiobutton", kind="ttk_Radiobutton"),
            "CTtkScale": UiInterfaceEntry(public_name="CTtkScale", kind="ttk_Scale"),
            "CTtkScrollbar": UiInterfaceEntry(public_name="CTtkScrollbar", kind="ttk_Scrollbar"),
            "CTtkSpinbox": UiInterfaceEntry(public_name="CTtkSpinbox", kind="ttk_Spinbox"),
    }))

    class mounts:
        grid = MountSelector.named("grid")
        pack = MountSelector.named("pack")
        pane = MountSelector.named("pane")
        tab = MountSelector.named("tab")

    @classmethod
    def __element(cls, *, kind: str, kwds: dict[str, Any]) -> UIElement:
        return UIElement(kind=kind, props=dict(kwds))
