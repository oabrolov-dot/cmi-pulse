import json
from pathlib import Path
from typing import Any, Dict

from app.i18n.uz_cyrl import latin_to_cyrillic_uz

I18N_DIR = Path(__file__).resolve().parent
_CACHE: Dict[str, Dict[str, str]] = {}


def db_lang(lang: str) -> str:
    if lang == "uz-cyrl":
        return "uz"
    return lang if lang in ("en", "ru", "uz") else "en"


def tr_text(val: Any, lang: str) -> Any:
    if lang == "uz-cyrl" and isinstance(val, str):
        return latin_to_cyrillic_uz(val)
    return val


def get_translations(lang: str) -> Dict[str, str]:
    if lang not in ("en", "ru", "uz", "uz-cyrl"):
        lang = "en"
    if lang not in _CACHE:
        if lang == "uz-cyrl":
            base = get_translations("uz")
            _CACHE["uz-cyrl"] = {k: latin_to_cyrillic_uz(v) for k, v in base.items()}
        else:
            path = I18N_DIR / f"{lang}.json"
            _CACHE[lang] = json.loads(path.read_text(encoding="utf-8"))
    return _CACHE[lang]
