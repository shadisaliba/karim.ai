"""Load config.yaml and merge with .env variables."""

import os
import yaml
from dotenv import load_dotenv


def load_config(config_path: str = None, env_path: str = None) -> dict:
    """Load config.yaml, merge with .env, validate required fields."""
    if config_path is None:
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    if env_path is None:
        env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")

    # Load .env
    if os.path.exists(env_path):
        load_dotenv(env_path, override=True)

    # Load YAML
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)

    if config is None:
        raise ValueError("config.yaml is empty")

    # Resolve ${ENV_VAR} references in notification config
    _resolve_env_vars(config)

    # Validate required fields
    required = ["mode", "instruments", "allocated_capital", "primary_exchange"]
    karim = config.get("karim", {})
    for field_name in required:
        if field_name not in karim:
            raise ValueError(f"Required config field missing: karim.{field_name}")

    return config


def _resolve_env_vars(obj):
    """Recursively resolve ${ENV_VAR} patterns in config values."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
                env_name = value[2:-1]
                obj[key] = os.environ.get(env_name, "")
            elif isinstance(value, (dict, list)):
                _resolve_env_vars(value)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            if isinstance(item, str) and item.startswith("${") and item.endswith("}"):
                env_name = item[2:-1]
                obj[i] = os.environ.get(env_name, "")
            elif isinstance(item, (dict, list)):
                _resolve_env_vars(item)
