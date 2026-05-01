"""
S.T.A.S.I.S. Config Loader
----------------------------
Reads config/settings.json and provides a single access point
for all user-configurable settings.

Any module can import this:
    from config.config_loader import config
    twitch = config.get("user", "twitch_username")
"""

import json
from pathlib import Path
from typing import Any, Optional

CONFIG_FILE = Path(__file__).resolve().parent / "settings.json"


class ConfigLoader:
    def __init__(self):
        self._data = {}
        self._load()

    def _load(self):
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"[STASIS CONFIG] Failed to load settings.json: {e}")
                self._data = {}
        else:
            print("[STASIS CONFIG] No settings.json found. Using defaults.")

    def get(self, section: str, key: str, fallback: Any = None) -> Any:
        """
        Get a value from a config section.
        Example: config.get("user", "twitch_username")
        """
        section_data = self._data.get(section, {})
        value = section_data.get(key, fallback)
        # Treat null JSON as None/fallback
        return value if value is not None else fallback

    def get_section(self, section: str) -> dict:
        return {k: v for k, v in self._data.get(section, {}).items()
                if not k.startswith("_")}

    def save(self, section: str, key: str, value: Any):
        """Persist a setting change back to disk."""
        if section not in self._data:
            self._data[section] = {}
        self._data[section][key] = value
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
        except IOError as e:
            print(f"[STASIS CONFIG] Failed to save settings: {e}")

    @property
    def twitch_username(self) -> Optional[str]:
        return self.get("user", "twitch_username")

    @property
    def default_game(self) -> str:
        return self.get("stream", "default_game", "siege")

    @property
    def ai_model(self) -> str:
        return self.get("ai", "model", "mistral")

    @property
    def launch_obs_on_stream(self) -> bool:
        return self.get("stream", "launch_obs_on_stream", False)


# Singleton — import this anywhere
config = ConfigLoader()
