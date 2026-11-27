import json
import os
from pathlib import Path
from typing import Any, Dict
from dotenv import load_dotenv


def load_config(config_path: str = "config/strategy.json") -> Dict[str, Any]:
    """Loads strategy configuration from JSON and environment variables from .env."""
    load_dotenv()
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with path.open("r", encoding="utf-8") as f:
        cfg = json.load(f)

    cfg["mt5_credentials"] = {
        "login": int(os.getenv("MT5_LOGIN")) if os.getenv("MT5_LOGIN") else None,
        "password": os.getenv("MT5_PASSWORD") or None,
        "server": os.getenv("MT5_SERVER") or None,
        "path": os.getenv("MT5_PATH") or None,
    }
    return cfg
