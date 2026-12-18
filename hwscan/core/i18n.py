"""Internationalization (i18n) and localization scaffolding for Hardware Gauntlet."""

import os
import json
from typing import Dict, Optional

_CURRENT_LOCALE = "en"
_TRANSLATIONS: Dict[str, Dict[str, str]] = {}
_LOCALES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "locales")


def get_locales_dir() -> str:
    """Return the absolute directory path where locale JSON files are stored."""
    return _LOCALES_DIR


def load_locale(lang: str) -> Dict[str, str]:
    """Load translation dictionary for specified language code."""
    if lang in _TRANSLATIONS:
        return _TRANSLATIONS[lang]

    filepath = os.path.join(_LOCALES_DIR, f"{lang}.json")
    if not os.path.exists(filepath):
        # Fallback to English if file does not exist
        if lang != "en":
            return load_locale("en")
        _TRANSLATIONS[lang] = {}
        return {}

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                _TRANSLATIONS[lang] = data
                return data
    except Exception:
        pass

    _TRANSLATIONS[lang] = {}
    return {}


def set_locale(lang: str) -> None:
    """Set active UI locale."""
    global _CURRENT_LOCALE
    _CURRENT_LOCALE = lang.lower().strip()
    load_locale(_CURRENT_LOCALE)


def get_locale() -> str:
    """Get active UI locale."""
    return _CURRENT_LOCALE


def _t(key: str, default: Optional[str] = None, **kwargs) -> str:
    """Translate a localization key into the active locale with parameter interpolation.
    
    Falls back to English if key is missing in active locale, or default string.
    """
    dict_active = load_locale(_CURRENT_LOCALE)
    template = dict_active.get(key)
    if template is None and _CURRENT_LOCALE != "en":
        dict_en = load_locale("en")
        template = dict_en.get(key)

    if template is None:
        template = default if default is not None else key

    if "{version}" in template and "version" not in kwargs:
        from hwscan import __version__
        kwargs = dict(kwargs, version=__version__)

    if kwargs:
        try:
            return template.format(**kwargs)
        except Exception:
            return template
    return template
