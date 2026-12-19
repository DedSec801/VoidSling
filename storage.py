# -*- coding: utf-8 -*-
"""Работа с диском: каталог приложения, рекорды (voidsling_record.json) и Settings (voidsling_settings.json)."""

import json
import math
import os
import sys

from config import (
    DEFAULT_FPS_LIMIT,
    FPS_OPTIONS,
    GLOW_OPTIONS,
    QUALITY_ORDER,
    QUALITY_PRESETS,
    SPACE_OPTIONS,
)
from utils import clamp


def _safe_int(value, default, lo=None, hi=None):
    """Безопасно приводит значение из JSON к int, отсекая bool, None, NaN, inf и битые строки."""
    if isinstance(value, bool) or value is None:
        return default
    try:
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return default
        num = int(value)
    except (ValueError, TypeError, OverflowError):
        return default
    if lo is not None and hi is not None:
        return int(clamp(num, lo, hi))
    if lo is not None:
        return max(lo, num)
    if hi is not None:
        return min(hi, num)
    return num


def _atomic_write_json(path, payload, **dump_kwargs):
    """Атомарная запись JSON через временный файл (защита от обрыва питания и битых 0-байтных файлов)."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, **dump_kwargs)
    os.replace(tmp_path, path)


# ---------------------------------------------------------------- рекорды
def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def record_paths():
    fallback = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "VoidSling")
    return [
        os.path.join(app_dir(), "voidsling_record.json"),
        os.path.join(fallback, "voidsling_record.json"),
    ]


def load_record():
    best = {"score": 0, "wave": 0}
    for path in record_paths():
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                continue
            score = _safe_int(data.get("score", 0), 0, lo=0)
            wave = _safe_int(data.get("wave", 0), 0, lo=0)
            if score > best["score"] or (score == best["score"] and wave > best["wave"]):
                best = {"score": score, "wave": wave}
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return best


def save_record(record):
    if not isinstance(record, dict):
        return False
    clean = {
        "score": _safe_int(record.get("score", 0), 0, lo=0),
        "wave": _safe_int(record.get("wave", 0), 0, lo=0),
    }
    for path in record_paths():
        try:
            _atomic_write_json(path, clean)
            return True
        except OSError:
            continue
    return False


# ---------------------------------------------------------------- настройки (voidsling_settings.json)
def settings_paths():
    fallback = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "VoidSling")
    return [
        os.path.join(app_dir(), "voidsling_settings.json"),
        os.path.join(fallback, "voidsling_settings.json"),
    ]


class Settings:
    """Централизованное хранилище настроек с автосохранением в voidsling_settings.json."""

    DEFAULTS = {
        # Вкладка 1 — ГРАФИКА
        "quality_preset": "ВЫСОКОЕ",
        "fps_limit": DEFAULT_FPS_LIMIT,
        "vsync": False,
        "fullscreen": False,
        "glow_quality": "ВЫСОКОЕ",
        "space_detail": "СРЕДНЯЯ",
        "arena_grid": True,
        "show_fps": False,
        # Вкладка 2 — ЭФФЕКТЫ
        "particle_density": 100,
        "screen_shake": 100,
        "hitstops": True,
        "damage_flash": 100,
        "trails": True,
        "floating_text": True,
        "grav_waves": True,
        # Вкладка 3 — ЗВУК И МУЗЫКА
        "master_volume": 85,
        "music_volume": 70,
        "music_muted": False,
        "sfx_volume": 85,
        "ui_volume": 80,
        # Вкладка 4 — ВЕРСИЯ И ОБНОВЛЕНИЯ
        "auto_check_updates": True,
    }

    def __init__(self):
        self.data = dict(self.DEFAULTS)
        self.load()

    def get(self, key):
        return self.data.get(key, self.DEFAULTS.get(key))

    def set(self, key, value, autosave=True):
        self.data[key] = value
        self._sanitize()
        if autosave:
            self.save()

    def apply_preset(self, preset_name, autosave=True):
        if preset_name not in QUALITY_PRESETS:
            return
        self.data["quality_preset"] = preset_name
        for k, v in QUALITY_PRESETS[preset_name].items():
            self.data[k] = v
        self._sanitize()
        if autosave:
            self.save()

    def reset_defaults(self):
        self.data = dict(self.DEFAULTS)
        self.save()

    def _sanitize(self):
        d = self.data
        if d.get("quality_preset") not in QUALITY_ORDER:
            d["quality_preset"] = "ВЫСОКОЕ"
        fps_val = d.get("fps_limit")
        if isinstance(fps_val, bool) or fps_val not in FPS_OPTIONS:
            d["fps_limit"] = DEFAULT_FPS_LIMIT
        if d.get("glow_quality") not in GLOW_OPTIONS:
            d["glow_quality"] = "ВЫСОКОЕ"
        if d.get("space_detail") not in SPACE_OPTIONS:
            d["space_detail"] = "СРЕДНЯЯ"
        for bk in (
            "vsync",
            "fullscreen",
            "arena_grid",
            "show_fps",
            "hitstops",
            "trails",
            "floating_text",
            "grav_waves",
            "music_muted",
            "auto_check_updates",
        ):
            raw_b = d.get(bk, self.DEFAULTS[bk])
            d[bk] = raw_b if isinstance(raw_b, bool) else bool(self.DEFAULTS[bk] if raw_b is None else raw_b)
        d["particle_density"] = _safe_int(d.get("particle_density"), 100, 25, 150)
        for vk in ("screen_shake", "damage_flash", "master_volume", "music_volume", "sfx_volume", "ui_volume"):
            d[vk] = _safe_int(d.get(vk), self.DEFAULTS[vk], 0, 100)

    def load(self):
        for path in settings_paths():
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict):
                    merged = dict(self.DEFAULTS)
                    for k in self.DEFAULTS:
                        if k in raw:
                            merged[k] = raw[k]
                    self.data = merged
                    self._sanitize()
                    return True
            except (OSError, ValueError, TypeError, AttributeError):
                continue
        self.data = dict(self.DEFAULTS)
        self._sanitize()
        return False

    def save(self):
        self._sanitize()
        for path in settings_paths():
            try:
                _atomic_write_json(path, self.data, ensure_ascii=False, indent=2)
                return True
            except OSError:
                continue
        return False


ACTIVE_SETTINGS = Settings()
