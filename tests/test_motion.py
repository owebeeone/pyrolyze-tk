"""Generated Tk motion signatures and real event-loop checks."""
import inspect
import os
from pathlib import Path
import subprocess
import sys

import pytest

from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk


def test_motion_catalog():
    for kind, spec in Tk.WIDGET_SPECS.items():
        supported = ("background" in spec.props and kind != "Menu" or "pack" in spec.mount_points
                     or kind == "Notebook" or kind.startswith("ttk_") and kind.lower().endswith("button"))
        name = next(entry.public_name for entry in Tk.UI_INTERFACE.entries.values() if entry.kind == kind)
        params = inspect.signature(getattr(Tk, name)).parameters
        assert ("motion" in params) == supported, kind
        if supported:
            assert params["motion"].kind == inspect.Parameter.KEYWORD_ONLY
            assert "Motion" in params["motion"].annotation
            assert spec.props["motion"].annotation.value


@pytest.mark.parametrize("mode", ["direct", "transactional"])
def test_motion(mode):
    if sys.platform == "linux" and not os.environ.get("DISPLAY"):
        pytest.skip("Tk requires a display")
    subprocess.run([sys.executable, "-c", "import pyrolyze; import motion_scenario as m; m.exercise()"],
                   cwd=Path(__file__).parent, env=dict(os.environ, PYROLYZE_RUNTIME_MODE=mode),
                   check=True, timeout=60)
