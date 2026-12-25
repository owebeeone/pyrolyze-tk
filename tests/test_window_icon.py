"""The portable window icon mount on native Tk windows."""

import os
import subprocess
import sys

import pytest

pytest.importorskip("tkinter")
pytest.importorskip("PIL")


@pytest.mark.parametrize("mode", ["transactional", "direct"])
def test_window_icon_follows_its_mounted_node(mode: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", _ICON],
        env={**os.environ, "PYROLYZE_RUNTIME_MODE": mode},
        capture_output=True, text=True, timeout=25,
    )
    assert result.returncode == 0, result.stdout + result.stderr


_ICON = '''
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from PIL import Image
from pyrolyze.compiler import load_transformed_namespace
from pyrolyze_tk.native_host import mount_root
from pyrolyze_tk.windows import TkWindow
calls = []
TkWindow.iconphoto = lambda self, default, *images: calls.append(
    (self.title(), default, [i.width() for i in images], images[0].get(8, 8)))
TkWindow.iconbitmap = lambda self, bitmap: calls.append((self.title(), bitmap))
source = """
from pyrolyze.api import advertise_mount, mount, mount_key, pyrolyze, use_state
from pyrolyze.windows import Window, WindowIcon, WindowRoot, child_windows, window_icon

SLOT = mount_key("app icon")

@pyrolyze
def shell():
    with Window("Document"):
        advertise_mount(SLOT, target=window_icon, expose=True)
        with mount(child_windows):
            Window("Inspector")

@pyrolyze
def app(probe, first):
    images, set_images = use_state(first)
    probe["images"] = set_images
    with WindowRoot():
        with shell():
            if images:
                with mount(SLOT):
                    WindowIcon(images)
"""
app = load_transformed_namespace(dedent(source), module_name="native_window_icon")["app"]
with TemporaryDirectory() as folder:
    def draw(color):
        paths = tuple(Path(folder, f"{color}-{size}.png") for size in (16, 32))
        for path, size in zip(paths, (16, 32)):
            Image.new("RGBA", (size, size), color).save(path)
        return paths
    red, blue = draw("red"), draw("blue")
    probe = {}
    root = mount_root(app, probe, red)
    try:
        def flush():
            root.context.run_pending_invalidations()
            root.reconcile()
        def shown():
            latest = {title: rest for title, *rest in calls if title}
            calls.clear()
            return latest
        def everywhere(color):
            return {title: [False, [16, 32], color] for title in ("Document", "Inspector")}
        document, = root.windows
        assert shown() == everywhere((255, 0, 0))
        probe["images"](blue)
        flush()
        assert root.windows == (document,) and shown() == everywhere((0, 0, 255))
        probe["images"](())
        flush()
        assert shown() == {"Document": [""], "Inspector": [""]}
    finally:
        root.close()
'''
