"""Interface language (like the language setting on a phone): English and Krio.

English is the default. A person can switch the whole app to another language
after signing in, and back to English at any time.

How it works
------------
* Every piece of text in the screens is written in English inside ``tr("...")``.
* ``tr`` looks the English text up in ``agrilink/locales/<code>.json``.
  If the text is not translated yet, English is shown - the app never breaks.
* To add or fix a language you only edit its JSON file; no programming needed.
  ``locales/template.json`` lists every English text that can be translated.

(The farmer's *tribe* is a different thing: it is data we collect about the farmer.)
"""
from __future__ import annotations

import json
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent / "locales"

# code -> name shown in the language menu (each name is written in its own language)
LANGUAGES: dict[str, str] = {
    "en": "English",
    "kri": "Krio",
}
DEFAULT_LANGUAGE = "en"

_current = DEFAULT_LANGUAGE
_cache: dict[str, dict[str, str]] = {}


def _load(code: str) -> dict[str, str]:
    if code not in _cache:
        path = LOCALES_DIR / f"{code}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        # ignore empty values so an unfinished template falls back to English
        _cache[code] = {k: v for k, v in data.items() if isinstance(v, str) and v.strip()}
    return _cache[code]


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGES else DEFAULT_LANGUAGE


def current_language() -> str:
    return _current


def reload_translations() -> None:
    """Forget cached files (used after editing a JSON file while the app is open)."""
    _cache.clear()


def coverage(code: str, keys) -> tuple[int, int]:
    """(translated, total) - how much of the interface a language already covers."""
    table = _load(code)
    keys = list(keys)
    return sum(1 for k in keys if k in table), len(keys)


def tr(text: str) -> str:
    """Return ``text`` in the current language (or unchanged if there is no translation)."""
    if _current == DEFAULT_LANGUAGE or not text:
        return text
    return _load(_current).get(text, text)
