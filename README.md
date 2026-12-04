# Pyrolyze tk backend

Install the `pyrolyze-tk` distribution with a compatible Pyrolyze core. Use `get_unified_native_library(backend="tk")` or import the native catalog from `pyrolyze_tk.generated_library`.

The examples directory contains native applications demonstrating the backend.

Tk requires a Python installation built with Tcl/Tk.

The unpublished candidate is pinned to core `0.0.0+backends.split`. Run the
backend tests from this repository with its candidate wheel, matching core,
and pytest installed.

```sh
python -m pytest -q
```

The offline generator entry point is
`python -m pyrolyze_tools.generate_grouped_tk_library --help`. Generated definitions live
under `src/pyrolyze_tk`.
