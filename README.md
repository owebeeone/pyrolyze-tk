# pyrolyze-tk

The Tk backend for [PyRolyze](https://github.com/owebeeone/pyrolyze), a
compile-time reactive UI framework for Python. It renders PyRolyze components
as native tkinter and ttk widgets.

Documentation: <https://owebeeone.github.io/pyrolyze/>, including the
[Qt and Tk backends guide](https://owebeeone.github.io/pyrolyze/guide/backends/).

```sh
pip install pyrolyze pyrolyze-tk
```

Requires PyRolyze 0.1.2 or later (below 0.2) and Python 3.12 or later built with Tcl/Tk (the
standard `tkinter` module).

## Two ways to author UI

- **The unified library** gives portable controls such as buttons, text
  fields, and sliders. Core finds the Tk implementation through its
  `pyrolyze.backends` entry point:

  ```python
  from pyrolyze.unified import get_unified_native_library

  ui = get_unified_native_library(backend="tk")
  ```

- **The native library** exposes every generated tkinter and ttk widget and
  its mount points (`pack`, `grid`, notebook tabs, ...), for example
  `Tk.CTtkFrame`, `Tk.CTtkLabel` and `Tk.mounts.pack(...)`:

  ```python
  from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk
  ```

The two mix freely in one component tree.

## A minimal application

PyRolyze compiles modules that start with a `#@pyrolyze` line. Put the UI in
its own module, `hello_ui.py`:

```python
#@pyrolyze
from pyrolyze.api import UIElement, call_native, mount, pyrolyze, use_state
from pyrolyze.unified import get_unified_native_library
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk

ui = get_unified_native_library(backend="tk")


@pyrolyze
def counter_button(count: int, set_count) -> None:
    button = ui.push_button(
        text=f"Clicked {count} times",
        on_command=lambda: set_count(lambda current: current + 1),
    )
    call_native(UIElement)(kind=button.kind, props=dict(button.props))


@pyrolyze
def hello() -> None:
    count, set_count = use_state(0)
    with Tk.CTtkFrame():
        with mount(Tk.mounts.pack(padx=8, pady=8)):
            Tk.CTtkLabel(text="Hello from PyRolyze")
            counter_button(count, set_count)
```

and host it from `app.py` with the native Tk host:

```python
import pyrolyze  # installs the import hook for #@pyrolyze modules
from pyrolyze.runtime import RenderContext, dirtyof
from pyrolyze_tk.native_host import create_host, reconcile_window_content

from hello_ui import hello

host = create_host("Hello PyRolyze")  # the Tk root stays withdrawn until run()
ctx = RenderContext()


def reconcile() -> None:
    reconcile_window_content(host, ctx.committed_ui())


ctx.set_flush_poster(lambda flush: host.root.after(0, lambda: (flush(), reconcile())))
ctx.mount(lambda: hello._pyrolyze_meta._func(ctx, dirtyof()))
reconcile()
if __name__ == "__main__":
    try:
        raise SystemExit(host.run())
    finally:
        ctx.close_app_contexts()
```

Run it with `python app.py`. Each click updates the state, and PyRolyze
reconciles the changed label into the existing button.

Generated widgets accept `on_mount(widget)` and `on_unmount(widget)`
callbacks. Mount callbacks run after the widget is configured. Unmount
callbacks run while the widget is still available, including when you
dispose of the mounted tree with `host.close()`.

## The import hook and pytest

Importing `pyrolyze` installs an import hook that compiles any module whose
first or second line is `#@pyrolyze`, so `#@pyrolyze` modules import like
ordinary Python. PyRolyze also registers a pytest plugin that installs the
hook before collection, so tests can import those modules directly; disable it
with `pytest -p no:pyrolyze`.

## Motion

Use matching development checkouts of PyRolyze and this backend. Run
`python examples/run_motion.py` to try the [native pack and grid example](examples/motion_ui.py).
Reverse twice during a transition, try Spring, then switch to Reduced or Instant.
Clicking a row increments its local counter and moves it to the top. Switching
layout owners in this example recreates the rows.

```python
from pyrolyze.api import app_context_override, keyed, mount, pyrolyze, use_state
from pyrolyze.motion import (
    MOTION_POLICY, BackgroundMotion, ButtonMotion, Curve, LayoutMotion, Mode, Motion, MotionPolicy,
)
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk
from pyrolyze_tk.native_host import mount_root

defaults = MotionPolicy(layout=LayoutMotion(duration_ms=180), button=ButtonMotion())

@pyrolyze
def list_view():
    order, change = use_state(("Alpha", "Bravo", "Charlie"))
    policy, replace = use_state(defaults)
    with app_context_override[MOTION_POLICY](policy):
        with Tk.CFrame():
            with mount(Tk.mounts.pack(fill="x")):
                Tk.CTtkButton(text="Reverse", on_command=lambda: change(order[::-1]))
                Tk.CTtkButton(text="Reduce", on_command=lambda: replace(
                    policy.with_defaults(mode=Mode.REDUCED)))
                Tk.CTtkButton(text="Restore", on_command=lambda: replace(defaults))
            for name in keyed(order, key=lambda n: n):
                with mount(Tk.mounts.pack(fill="x")):
                    Tk.CLabel(text=name)

root = mount_root(list_view, configure_store=lambda store: store.provide(MOTION_POLICY, defaults))
```

Effects start off. Set the host policy once and replace immutable scope
values through state. Omission inherits the family default. Use
`motion=Motion.DEFAULT` to opt into a preset, a typed recipe to customise
it, or `Motion.OFF` to disable local effects. A parent can still move a
child that opts out. The strictest enclosing mode wins. Reduced settles
geometry and permits colour changes. Instant also settles colour and
feedback. On Windows the backend samples the system animation preference
at transition and frame boundaries. Elsewhere set an explicit app policy.

- **LayoutMotion** applies to Tk and ttk frames and label frames. Native
  pack or grid manages nonfocusable placeholder frames. Real controls keep
  their identity and use place for the displayed bounds. Consequently
  manager introspection sees the placeholders. Leave motion off on a
  frame where external code manages geometry. Stable keys keep compatible
  children alive under one owner. Removal retires the widget immediately
  and neighbours slide into the gap. The default ease lasts 180 ms.
  `LayoutMotion(Curve.SPRING)` preserves velocity when interrupted.
- **ButtonMotion** animates foreground feedback on Tk and ttk buttons,
  checkbuttons, radiobuttons and menubuttons. Native bindings retain
  command delivery, focus and keyboard input. Theme and state colours
  can override the feedback.
- **BackgroundMotion** interpolates valid Tk colour names supplied through
  writable background or bg options. Native themes can hide the result.
  On frames and buttons, the standard preset selects layout and feedback
  respectively. An explicit background recipe keeps the other inherited
  family setting.
- **Magic Tabs** uses the layout policy on its generated Notebook in
  Transactional Mode. A temporary canvas paints moving headers over the
  native tabs, using visible tab IDs and measured ttk slots. Clicks and
  drag targets follow the displayed faces. Pressing holds the strip until
  release or cancellation. Native pages, selection and keyboard navigation
  stay in the Notebook. Moves between panes animate each strip separately.
  Native accessibility geometry can reflect committed slots during a move.
  Plain ttk notebooks retain their native header rendering.

## Learn more

- [PyRolyze documentation](https://github.com/owebeeone/pyrolyze/tree/main/docs/user)
- [Examples for this backend](https://github.com/owebeeone/pyrolyze-tk/tree/main/examples),
  including a reactive grid
- [Issue tracker](https://github.com/owebeeone/pyrolyze-tk/issues)

## Development

From a checkout, install the package with its test extra and run the suite:

```sh
pip install -e ".[test]"
python -m pytest -q
```

## License

LGPL-2.1-or-later. See
[LICENSE](https://github.com/owebeeone/pyrolyze-tk/blob/main/LICENSE).
