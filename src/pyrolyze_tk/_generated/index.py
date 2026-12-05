"""Generated name-only inventory; importing it never imports shards."""
from dataclasses import dataclass
from types import MappingProxyType

@dataclass(frozen=True, slots=True)
class DefinitionEntry:
    module_name: str
    class_name: str
    public_name: str
    family: str

GENERATION = '7ce9f351d3572855a53c1b501e1e612604c48ad8c96f9669225e4250c08a016e'
MAXIMUM_KINDS = 4
ROOT_MODULE = 'tkinter'
ENTRIES = MappingProxyType({
    'Canvas': DefinitionEntry('family_746b696e746572_0000', 'TkinterUiLibrary', 'CCanvas', 'tkinter'),
    'Listbox': DefinitionEntry('family_746b696e746572_0000', 'TkinterUiLibrary', 'CListbox', 'tkinter'),
    'Menu': DefinitionEntry('family_746b696e746572_0000', 'TkinterUiLibrary', 'CMenu', 'tkinter'),
    'Message': DefinitionEntry('family_746b696e746572_0000', 'TkinterUiLibrary', 'CMessage', 'tkinter'),
    'Text': DefinitionEntry('family_746b696e746572_0001', 'TkinterUiLibrary', 'CText', 'tkinter'),
    'tkinter_Button': DefinitionEntry('family_746b696e746572_0001', 'TkinterUiLibrary', 'CButton', 'tkinter'),
    'tkinter_Checkbutton': DefinitionEntry('family_746b696e746572_0001', 'TkinterUiLibrary', 'CCheckbutton', 'tkinter'),
    'tkinter_Entry': DefinitionEntry('family_746b696e746572_0001', 'TkinterUiLibrary', 'CEntry', 'tkinter'),
    'tkinter_Frame': DefinitionEntry('family_746b696e746572_0002', 'TkinterUiLibrary', 'CFrame', 'tkinter'),
    'tkinter_Label': DefinitionEntry('family_746b696e746572_0002', 'TkinterUiLibrary', 'CLabel', 'tkinter'),
    'tkinter_LabelFrame': DefinitionEntry('family_746b696e746572_0002', 'TkinterUiLibrary', 'CLabelFrame', 'tkinter'),
    'tkinter_Menubutton': DefinitionEntry('family_746b696e746572_0002', 'TkinterUiLibrary', 'CMenubutton', 'tkinter'),
    'tkinter_OptionMenu': DefinitionEntry('family_746b696e746572_0003', 'TkinterUiLibrary', 'COptionMenu', 'tkinter'),
    'tkinter_PanedWindow': DefinitionEntry('family_746b696e746572_0003', 'TkinterUiLibrary', 'CPanedWindow', 'tkinter'),
    'tkinter_Radiobutton': DefinitionEntry('family_746b696e746572_0003', 'TkinterUiLibrary', 'CRadiobutton', 'tkinter'),
    'tkinter_Scale': DefinitionEntry('family_746b696e746572_0003', 'TkinterUiLibrary', 'CScale', 'tkinter'),
    'tkinter_Scrollbar': DefinitionEntry('family_746b696e746572_0004', 'TkinterUiLibrary', 'CScrollbar', 'tkinter'),
    'tkinter_Spinbox': DefinitionEntry('family_746b696e746572_0004', 'TkinterUiLibrary', 'CSpinbox', 'tkinter'),
    'Dialog': DefinitionEntry('family_746b696e7465722e6469616c6f67_0000', 'TkinterUiLibrary', 'CDialog', 'tkinter.dialog'),
    'scrolledtext_ScrolledText': DefinitionEntry('family_746b696e7465722e7363726f6c6c656474657874_0000', 'TkinterUiLibrary', 'CScrolledtextScrolledText', 'tkinter.scrolledtext'),
    'Combobox': DefinitionEntry('family_746b696e7465722e74746b_0000', 'TkinterUiLibrary', 'CCombobox', 'tkinter.ttk'),
    'LabeledScale': DefinitionEntry('family_746b696e7465722e74746b_0000', 'TkinterUiLibrary', 'CLabeledScale', 'tkinter.ttk'),
    'Labelframe': DefinitionEntry('family_746b696e7465722e74746b_0000', 'TkinterUiLibrary', 'CLabelframe', 'tkinter.ttk'),
    'Notebook': DefinitionEntry('family_746b696e7465722e74746b_0000', 'TkinterUiLibrary', 'CNotebook', 'tkinter.ttk'),
    'Panedwindow': DefinitionEntry('family_746b696e7465722e74746b_0001', 'TkinterUiLibrary', 'CPanedwindow', 'tkinter.ttk'),
    'Progressbar': DefinitionEntry('family_746b696e7465722e74746b_0001', 'TkinterUiLibrary', 'CProgressbar', 'tkinter.ttk'),
    'Separator': DefinitionEntry('family_746b696e7465722e74746b_0001', 'TkinterUiLibrary', 'CSeparator', 'tkinter.ttk'),
    'Sizegrip': DefinitionEntry('family_746b696e7465722e74746b_0001', 'TkinterUiLibrary', 'CSizegrip', 'tkinter.ttk'),
    'Treeview': DefinitionEntry('family_746b696e7465722e74746b_0002', 'TkinterUiLibrary', 'CTreeview', 'tkinter.ttk'),
    'ttk_Button': DefinitionEntry('family_746b696e7465722e74746b_0002', 'TkinterUiLibrary', 'CTtkButton', 'tkinter.ttk'),
    'ttk_Checkbutton': DefinitionEntry('family_746b696e7465722e74746b_0002', 'TkinterUiLibrary', 'CTtkCheckbutton', 'tkinter.ttk'),
    'ttk_Entry': DefinitionEntry('family_746b696e7465722e74746b_0002', 'TkinterUiLibrary', 'CTtkEntry', 'tkinter.ttk'),
    'ttk_Frame': DefinitionEntry('family_746b696e7465722e74746b_0003', 'TkinterUiLibrary', 'CTtkFrame', 'tkinter.ttk'),
    'ttk_Label': DefinitionEntry('family_746b696e7465722e74746b_0003', 'TkinterUiLibrary', 'CTtkLabel', 'tkinter.ttk'),
    'ttk_Menubutton': DefinitionEntry('family_746b696e7465722e74746b_0003', 'TkinterUiLibrary', 'CTtkMenubutton', 'tkinter.ttk'),
    'ttk_OptionMenu': DefinitionEntry('family_746b696e7465722e74746b_0003', 'TkinterUiLibrary', 'CTtkOptionMenu', 'tkinter.ttk'),
    'ttk_Radiobutton': DefinitionEntry('family_746b696e7465722e74746b_0004', 'TkinterUiLibrary', 'CTtkRadiobutton', 'tkinter.ttk'),
    'ttk_Scale': DefinitionEntry('family_746b696e7465722e74746b_0004', 'TkinterUiLibrary', 'CTtkScale', 'tkinter.ttk'),
    'ttk_Scrollbar': DefinitionEntry('family_746b696e7465722e74746b_0004', 'TkinterUiLibrary', 'CTtkScrollbar', 'tkinter.ttk'),
    'ttk_Spinbox': DefinitionEntry('family_746b696e7465722e74746b_0004', 'TkinterUiLibrary', 'CTtkSpinbox', 'tkinter.ttk'),
})
