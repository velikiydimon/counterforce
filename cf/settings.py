"""Настройки игры: звук, кровь, регдолл, тени. Сохраняются в data/settings.json."""

import json
import os

from .constants import DATA_DIR, ensure_dirs

DEFAULTS = {
    "sound": True,
    "blood": True,
    "ragdoll": True,
    "shadows": True,
    "volume": 0.5,
    "player_name": "Player",
}


class Settings:
    def __init__(self):
        ensure_dirs()
        self.path = os.path.join(DATA_DIR, "settings.json")
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                for k in DEFAULTS:
                    if k in saved:
                        self.data[k] = saved[k]
            except (ValueError, OSError):
                pass

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key):
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def toggle(self, key):
        self.data[key] = not self.data.get(key, False)
        self.save()
        return self.data[key]