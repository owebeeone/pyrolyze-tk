from __future__ import annotations

from pathlib import Path
from typing import Any

from pyrolyze.compiler import load_transformed_namespace
from pyrolyze_tk.native_host import _sync_direct_root, create_host, reconcile_window_content
from pyrolyze.runtime import (
    AppContextKey,
    AppContextStore,
    DirectRenderContext,
    RenderContext,
    dirtyof,
    is_direct_mode,
)


SOURCE_PATH = Path(__file__).with_name("grid_app_tkinter.py")


def _load_component() -> Any:
    source = SOURCE_PATH.read_text(encoding="utf-8")
    namespace = load_transformed_namespace(
        source,
        module_name="examples.grid_app_tkinter",
        filename=str(SOURCE_PATH),
    )
    return namespace["grid_app_tkinter"]


def build_app_host() -> tuple[Any, RenderContext | DirectRenderContext]:
    component = _load_component()
    host = create_host("Native Tkinter Grid")
    if is_direct_mode():
        store = AppContextStore(host_app=host.root)
        ctx_direct = DirectRenderContext(
            engine=host.engine._engine,
            app_context_store=store,
            on_root_replaced=lambda replaced: _sync_direct_root(host, replaced),
        )

        def cleanup_direct() -> None:
            try:
                ctx_direct.unmount()
            finally:
                host.root_node = None
                host.root_widget = None

        cleanup_key = AppContextKey(
            "Native Tkinter Grid Direct Cleanup",
            lambda _root: cleanup_direct,
            close=lambda finish: finish(),
        )
        store.get(cleanup_key)
        host.root.protocol("WM_DELETE_WINDOW", lambda: (ctx_direct.close_app_contexts(), host.close()))
        ctx_direct.set_flush_poster(lambda callback: host.root.after(0, callback))
        mounted = ctx_direct.mount(component)
        _sync_direct_root(host, mounted)
        return host, ctx_direct

    ctx = RenderContext()

    def reconcile_host() -> None:
        reconcile_window_content(host, ctx.committed_ui())

    def render_root() -> None:
        component._pyrolyze_meta._func(ctx, dirtyof())

    def post_flush(callback: Any) -> None:
        host.root.after(
            0,
            lambda: (
                callback(),
                reconcile_host(),
            ),
        )

    ctx.set_flush_poster(post_flush)
    ctx.mount(render_root)
    reconcile_host()
    return host, ctx


def main() -> int:
    host, ctx = build_app_host()
    try:
        return host.run()
    finally:
        ctx.close_app_contexts()


if __name__ == "__main__":
    raise SystemExit(main())
