from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
BACKEND_PACKAGE_DIR = BACKEND_DIR / "app"


def _load_backend_create_app():
    backend_path = str(BACKEND_DIR)
    if backend_path not in sys.path:
        sys.path.insert(0, backend_path)

    package_init = BACKEND_PACKAGE_DIR / "__init__.py"
    spec = importlib.util.spec_from_file_location(
        "app",
        package_init,
        submodule_search_locations=[str(BACKEND_PACKAGE_DIR)],
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load backend app from {package_init}")

    module = importlib.util.module_from_spec(spec)
    sys.modules["app"] = module
    spec.loader.exec_module(module)
    return module.create_app, module


create_app, _backend_app_module = _load_backend_create_app()

app = create_app()
_backend_app_module.app = app

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
