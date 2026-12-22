"""Title menus retain native window controls and fall back to a compact bar."""

from types import SimpleNamespace

import pytest

pytest.importorskip("tkinter")
import tkinter as tk

import pyrolyze
from pyrolyze.desktop import PanelItem
from pyrolyze_tk.extensions import desktop


@pytest.mark.parametrize("inline", [False, True])
def test_title_menu_lifetime_and_action(monkeypatch, inline):
    root = tk.Tk()
    try:
        root.geometry("600x400+80+80")
        frame = tk.Frame(root)
        frame.pack(fill="x")
        root.update()
        if inline:
            monkeypatch.setattr(desktop, "_caption_grip", lambda window, **kw: None)
        calls = []
        palette = SimpleNamespace(scheme="light", canvas="#ffffff", text="#111111",
                                  window="#eeeeee", panel="#dddddd")
        shell = SimpleNamespace(appearance=SimpleNamespace(palette=palette), views={})
        item = PanelItem("menu", "primary", "Terminals", lambda: calls.append("menu"))
        binding = SimpleNamespace(shell=shell, kind="bar", items=lambda: [item],
                                  invoke=lambda chosen: chosen.action())
        menu = desktop.TitleMenu(frame, binding)
        shell.views[id(frame)] = menu
        try:
            menu.refresh()
            root.update()
            button = menu.controls["menu"]
            assert "Terminals" in button.cget("text")
            button.invoke()
            assert calls == ["menu"]
            assert not root.overrideredirect()
            if not inline and root.tk.call("tk", "windowingsystem") == "win32":
                assert menu.caption is not None
                assert button.winfo_rooty() < root.winfo_rooty()
                assert button.winfo_rootx() < root.winfo_rootx() + 150
                before = button.winfo_rootx()
                root.geometry("600x400+180+80")
                root.update()
                assert button.winfo_rootx() == before + 100
            else:
                assert menu.caption is None
                assert frame.winfo_height() < 50
        finally:
            caption = menu.caption
            menu.close()
        root.update()
        assert not button.winfo_exists()
        assert caption is None or not caption.winfo_exists()
        assert root.winfo_exists()
    finally:
        root.destroy()
