"""Tk widgets whose value lives in content or a variable, exposed through methods.

The generated specs declare ``text`` / ``checked`` props backed by these methods
(``AccessorKind.METHOD``), so authors pass plain values and the engine applies
them without Tk variables in author code.
"""

from __future__ import annotations

import tkinter
from tkinter import ttk
from typing import Any


class _EntryText:
    """Replace the whole single-line content of an Entry-like widget."""

    def get_text(self) -> str:
        return str(self.get())  # type: ignore[attr-defined]

    def set_text(self, value: Any) -> None:
        text = "" if value is None else str(value)
        if self.get_text() == text:
            return
        self.delete(0, "end")  # type: ignore[attr-defined]
        self.insert(0, text)  # type: ignore[attr-defined]


class ValueEntry(_EntryText, ttk.Entry):
    pass


class ValueSpinbox(_EntryText, tkinter.Spinbox):
    pass


class ValueCombobox(ttk.Combobox):
    def get_text(self) -> str:
        return str(self.get())

    def set_text(self, value: Any) -> None:
        text = "" if value is None else str(value)
        if self.get_text() != text:
            self.set(text)


class ValueText(tkinter.Text):
    def get_text(self) -> str:
        return str(self.get("1.0", "end-1c"))

    def set_text(self, value: Any) -> None:
        text = "" if value is None else str(value)
        if self.get_text() == text:
            return
        state = str(self.cget("state"))
        if state == "disabled":
            self.configure(state="normal")
        try:
            self.delete("1.0", "end")
            self.insert("1.0", text)
        finally:
            if state == "disabled":
                self.configure(state="disabled")


class ValueCheckbutton(ttk.Checkbutton):
    """Owns its ``BooleanVar`` so ``checked`` is a plain bool prop."""

    def __init__(self, master: Any = None, **kw: Any) -> None:
        super().__init__(master, **kw)
        self._checked_var = tkinter.BooleanVar(master=self, value=False)
        self.configure(variable=self._checked_var, onvalue=True, offvalue=False)

    def get_checked(self) -> bool:
        return bool(self._checked_var.get())

    def set_checked(self, value: Any) -> None:
        self._checked_var.set(bool(value))


class ValueRadiobutton(ttk.Radiobutton):
    """A radio button whose selection is a plain ``checked`` bool prop.

    ttk has no per-button "selected" option: a radio button is selected when its
    ``variable`` holds its ``value``. Without a ``variable`` ttk falls back to one
    global Tcl variable shared by every radio button, so this widget owns a private
    variable unless the author passes one (for example to group buttons).
    """

    def __init__(self, master: Any = None, **kw: Any) -> None:
        own_variable = kw.get("variable") is None
        super().__init__(master, **kw)
        if own_variable:
            self._own_var = tkinter.StringVar(master=self, value="")
            self.configure(variable=self._own_var)

    def _variable_name(self) -> str:
        return str(self.cget("variable"))

    def _on_value(self) -> str:
        return str(self.cget("value"))

    def _variable_value(self) -> str:
        try:
            return str(self.getvar(self._variable_name()))
        except tkinter.TclError:
            return ""

    def get_checked(self) -> bool:
        return self._variable_value() == self._on_value()

    def set_checked(self, value: Any) -> None:
        on = self._on_value()
        if bool(value):
            if self._variable_value() != on:
                self.setvar(self._variable_name(), on)
            return
        if self._variable_value() == on:
            # Clear only this button's selection; a shared variable naming another
            # button stays as it is.
            self.setvar(self._variable_name(), "" if on != "" else "\x00")


__all__ = [
    "ValueCheckbutton",
    "ValueCombobox",
    "ValueEntry",
    "ValueRadiobutton",
    "ValueSpinbox",
    "ValueText",
]
