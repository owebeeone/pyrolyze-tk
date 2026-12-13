"""ttk containers whose index placement also appends, on Tk 8.6 as on Tk 9.

The engine places notebook tabs and paned-window panes with ``insert(index, child)``.
Tk 9 treats an index equal to the child count as "append"; Tk 8.6 rejects it
("Slave index N out of bounds"), so these adapters append in that case.
"""

from __future__ import annotations

from tkinter import ttk
from typing import Any


class IndexedNotebook(ttk.Notebook):
    def index(self, tab_id: Any) -> int:
        strip = getattr(getattr(self, "_pyrolyze_motion", None), "strip", None)
        if strip and strip.moves and isinstance(tab_id, str) and tab_id.startswith("@"):
            x, y = tab_id[1:].split(",")
            return strip.index(int(x), int(y))
        return super().index(tab_id)

    def insert(self, pos: Any, child: Any, **kw: Any) -> Any:
        if isinstance(pos, int) and pos >= len(self.tabs()):
            return self.add(child, **kw)
        return super().insert(pos, child, **kw)


class IndexedPanedwindow(ttk.Panedwindow):
    def insert(self, pos: Any, child: Any, **kw: Any) -> Any:
        if isinstance(pos, int) and pos >= len(self.panes()):
            return self.add(child, **kw)
        return super().insert(pos, child, **kw)


__all__ = ["IndexedNotebook", "IndexedPanedwindow"]
