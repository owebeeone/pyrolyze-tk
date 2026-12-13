import pyrolyze  # Install the import hook before importing the UI.
from pyrolyze_tk.native_host import mount_root

from motion_ui import motion_demo


if __name__ == "__main__":
    root = mount_root(motion_demo, title="PyRolyze Tk motion")
    try:
        raise SystemExit(root.host.run())
    finally:
        root.close()
