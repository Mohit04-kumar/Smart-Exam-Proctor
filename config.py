from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent / "backend"
sys.path.insert(0, str(backend_dir))

config_path = backend_dir / "config.py"
spec = importlib.util.spec_from_file_location("backend_config", config_path)
if spec is None or spec.loader is None:
    raise ImportError(f"Unable to load backend config from {config_path}")

backend_config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backend_config)

globals().update({k: v for k, v in backend_config.__dict__.items() if not k.startswith("_")})
