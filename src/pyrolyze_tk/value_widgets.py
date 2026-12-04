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


__all__ = ["ValueCheckbutton", "ValueCombobox", "ValueEntry", "ValueSpinbox", "ValueText"]
