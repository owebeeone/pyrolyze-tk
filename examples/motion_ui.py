#@pyrolyze
"""Keyed Tk widgets with native pack and grid destinations."""

from pyrolyze.api import app_context_override, keyed, mount, pyrolyze, use_state
from pyrolyze.motion import (
    MOTION_POLICY, BackgroundMotion, ButtonMotion, Curve, LayoutMotion, Mode, Motion, MotionPolicy,
)
from pyrolyze_tk.generated_library import TkinterUiLibrary as Tk


@pyrolyze
def tile(number: int, select) -> None:
    count, change = use_state(0)
    Tk.CButton(text=f"Item {number}   ·   {count} clicks", width=23, height=2,
               on_command=lambda: (change(count+1), select(number)))


@pyrolyze
def motion_demo() -> None:
    items, arrange = use_state((1, 2, 3, 4))
    grid, set_grid = use_state(False)
    accent, paint = use_state(False)
    policy, replace = use_state(MotionPolicy(layout=LayoutMotion(), button=ButtonMotion()))
    with app_context_override[MOTION_POLICY](policy):
        with Tk.CFrame(padx=12, pady=12, motion=Motion.OFF):
            with mount(Tk.mounts.pack(fill="x", pady=4)):
                Tk.CLabel(text="Click an item to bring it to the top", height=2, fg="#102439",
                          bg="#99e4ce" if accent else "#d6e5ff", motion=BackgroundMotion())
                with Tk.CTtkFrame(motion=Motion.OFF):
                    with mount(Tk.mounts.pack(side="left")):
                        Tk.CTtkButton(text="Ease", on_command=lambda: replace(
                            policy.with_defaults(mode=Mode.NORMAL, layout=LayoutMotion())))
                        Tk.CTtkButton(text="Spring", on_command=lambda: replace(
                            policy.with_defaults(mode=Mode.NORMAL, layout=LayoutMotion(Curve.SPRING))))
                        Tk.CTtkButton(text="Reduced", on_command=lambda: replace(policy.with_defaults(mode=Mode.REDUCED)))
                        Tk.CTtkButton(text="Instant", on_command=lambda: replace(policy.with_defaults(mode=Mode.INSTANT)))
                with Tk.CTtkFrame(motion=Motion.OFF):
                    with mount(Tk.mounts.pack(side="left")):
                        Tk.CTtkButton(text="Reverse", on_command=lambda: (arrange(items[::-1]), paint(not accent)))
                        Tk.CTtkButton(text="Add", state="disabled" if len(items) >= 8 else "normal",
                                      on_command=lambda: arrange((max(items)+1, *items)))
                        Tk.CTtkButton(text="Remove", state="disabled" if len(items) == 1 else "normal",
                                      on_command=lambda: arrange(items[1:]))
                        Tk.CTtkButton(text="Use pack" if grid else "Use grid", on_command=lambda: set_grid(not grid))
            with mount(Tk.mounts.pack(fill="both", expand=True)):
                if grid:
                    with Tk.CFrame():
                        for k in keyed(items, key=lambda item: item):
                            with mount(Tk.mounts.grid(row=items.index(k)//2, column=items.index(k)%2,
                                                      padx=3, pady=3, sticky="nsew")):
                                tile(k, lambda n: arrange((n, *[x for x in items if x != n])))
                else:
                    with Tk.CFrame():
                        for k in keyed(items, key=lambda item: item):
                            with mount(Tk.mounts.pack(fill="x", pady=3)):
                                tile(k, lambda n: arrange((n, *[x for x in items if x != n])))
