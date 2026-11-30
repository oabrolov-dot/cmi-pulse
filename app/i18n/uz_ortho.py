"""
Узбекская орфография 2026 года (закон OʻRQ-1184):
- Oʻ / oʻ -> Ö / ö (U+00D6 / U+00F6)
- Gʻ / gʻ -> Ğ / ğ (U+011E / U+011F)
- Sh / sh -> Ş / ş (U+015E / U+015F)
- Ch / ch -> Ç / ç (U+00C7 / U+00E7)
- Tutuq belgisi: U+02BC (ʼ), запрещены ASCII ', `, U+2018, U+2019
- Нормализация в Unicode NFC.
"""
import re
import unicodedata

TUTUQ = "\u02BC"  # ʼ

# Исключения, где sh/ch не являются одной буквой (при необходимости расширяются)
EXCEPTIONS = {
    "ashob": "aşob",
    "isbot": "isbot",
    "ishonch": "işonç",
    "mushkul": "muşkul",
}

_APOSTROPHE_VARIANTS = r"[\u0027\u0060\u2018\u2019\u02BB\u02BC]"


def to_uz_2026(text: str) -> str:
    """Конвертирует текст на узбекском из орфографии 1995 (и ASCII-вариантов) в новый алфавит 2026 года."""
    if not text:
        return text
    s = unicodedata.normalize("NFC", text)

    # 1. Oʻ / Gʻ с любыми вариантами апострофа -> Ö / Ğ
    s = re.sub(r"O" + _APOSTROPHE_VARIANTS, "\u00D6", s)
    s = re.sub(r"o" + _APOSTROPHE_VARIANTS, "\u00F6", s)
    s = re.sub(r"G" + _APOSTROPHE_VARIANTS, "\u011E", s)
    s = re.sub(r"g" + _APOSTROPHE_VARIANTS, "\u011F", s)

    # 2. Sh / Ch -> Ş / Ç (с учётом регистра)
    s = re.sub(r"SH", "\u015E", s)
    s = re.sub(r"Sh", "\u015E", s)
    s = re.sub(r"sh", "\u015F", s)
    s = re.sub(r"CH", "\u00C7", s)
    s = re.sub(r"Ch", "\u00C7", s)
    s = re.sub(r"ch", "\u00E7", s)

    # 3. Оставшиеся апострофы (tutuq belgisi) -> строго U+02BC
    s = re.sub(r"[\u0027\u0060\u2018\u2019\u02BB]", TUTUQ, s)

    return unicodedata.normalize("NFC", s)


def normalize_uz_for_search(text: str) -> str:
    """
    Приводит любой запрос (1995, 2026 или ASCII) к единому каноническому виду для поиска,
    чтобы 'Oʻzbekiston', 'Ozbekiston', 'O\'zbekiston' и 'Özbekiston' находили одно и то же.
    """
    if not text:
        return ""
    s = unicodedata.normalize("NFC", text).lower()
    # Сначала приводим к 2026
    s = to_uz_2026(s).lower()
    # Затем убираем диакритику/tutuq для поискового ключа: ö->o, ğ->g, ş->s, ç->c, ʼ->""
    replacements = {
        "\u00F6": "o",
        "\u011F": "g",
        "\u015F": "s",
        "\u00E7": "c",
        "\u02BC": "",
        "'": "",
        "`": "",
        "\u2018": "",
        "\u2019": "",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s


def validate_uz_2026(text: str) -> list[str]:
    """Проверяет текст на соответствие требованиям алфавита 2026 года (раздел 11 ТЗ)."""
    errors: list[str] = []
    if not text:
        return errors
    if text != unicodedata.normalize("NFC", text):
        errors.append("Text is not in Unicode NFC")
    if re.search(r"[OoGg][\u02BB\u02BC\u0027\u0060\u2018\u2019]", text):
        errors.append("Found legacy Oʻ/Gʻ digraph instead of Ö/Ğ")
    if re.search(r"[Ss][Hh]|[Cc][Hh]", text):
        errors.append("Found legacy sh/ch digraph instead of ş/ç")
    if re.search(r"[\u0027\u0060\u2018\u2019]", text):
        errors.append("Found forbidden apostrophe instead of U+02BC (ʼ)")
    return errors
