import json
from pathlib import Path
from typing import Dict

I18N_DIR = Path(__file__).resolve().parent
_CACHE: Dict[str, Dict[str, str]] = {}


def get_translations(lang: str) -> Dict[str, str]:
    if lang not in ("en", "ru", "uz"):
        lang = "en"
    if lang not in _CACHE:
        path = I18N_DIR / f"{lang}.json"
        _CACHE[lang] = json.loads(path.read_text(encoding="utf-8"))
    return _CACHE[lang]
