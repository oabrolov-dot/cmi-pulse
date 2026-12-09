"""
Uzbek Latin (2026 reform / 1995) -> Uzbek Cyrillic (ўзбек кирилл) transliterator (FEAT-11).
Preserves Latin abbreviations, URLs, symbols (Li, Co, U, REE, USD, USGS, IEA, CMI, HHI, HS, W, NA).
"""
import re

PRESERVE_TOKENS = {
    "CMI", "USGS", "IEA", "WTO", "OECD", "EU", "RMIS", "CRMA", "SRM", "UN", "Comtrade",
    "USD", "LCE", "REO", "HHI", "HS", "HS6", "APA", "BibTeX", "CSV", "API", "REST",
    "OpenAPI", "Swagger", "DOJ", "FTC", "CIF", "LME", "WGI", "NA", "W", "EXPLORE", "ANALYZE",
    "Explore", "Analyze", "Treemap", "Ctrl+K", "Esc", "Critical", "Minerals", "Intelligence",
    "CC", "BY", "UZB", "KAZ", "KGZ", "TJK", "TKM", "CHN", "COD", "AUS", "USA", "CAN", "RUS",
}

DIGRAPHS = [
    ("sh", "ш"), ("Sh", "Ш"), ("SH", "Ш"),
    ("ch", "ч"), ("Ch", "Ч"), ("CH", "Ч"),
    ("ng", "нг"), ("Ng", "Нг"), ("NG", "НГ"),
    ("ya", "я"), ("Ya", "Я"), ("YA", "Я"),
    ("yo", "ё"), ("Yo", "Ё"), ("YO", "Ё"),
    ("yu", "ю"), ("Yu", "Ю"), ("YU", "Ю"),
    ("ye", "е"), ("Ye", "Е"), ("YE", "Е"),
    ("o‘", "ў"), ("O‘", "Ў"), ("o'", "ў"), ("O'", "Ў"),
    ("g‘", "ғ"), ("G‘", "Ғ"), ("g'", "ғ"), ("G'", "Ғ"),
    ("ö", "ў"), ("Ö", "Ў"),
    ("ğ", "ғ"), ("Ğ", "Ғ"),
    ("ş", "ш"), ("Ş", "Ш"),
    ("ç", "ч"), ("Ç", "Ч"),
    ("ts", "ц"), ("Ts", "Ц"),
]

SINGLE = {
    "a": "а", "A": "А",
    "b": "б", "B": "Б",
    "d": "д", "D": "Д",
    "e": "е", "E": "Е",
    "f": "ф", "F": "Ф",
    "g": "г", "G": "Г",
    "h": "ҳ", "H": "Ҳ",
    "i": "и", "I": "И",
    "j": "ж", "J": "Ж",
    "k": "к", "K": "К",
    "l": "л", "L": "Л",
    "m": "м", "M": "М",
    "n": "н", "N": "Н",
    "o": "о", "O": "О",
    "p": "п", "P": "П",
    "q": "қ", "Q": "Қ",
    "r": "р", "R": "Р",
    "s": "с", "S": "С",
    "t": "т", "T": "Т",
    "u": "у", "U": "У",
    "v": "в", "V": "В",
    "x": "х", "X": "Х",
    "y": "й", "Y": "Й",
    "z": "з", "Z": "З",
    "ʼ": "ъ", "'": "ъ", "ʻ": "ъ", "’": "ъ",
}


def _translit_word(word: str) -> str:
    if not word or word in PRESERVE_TOKENS or (len(word) <= 3 and word.isupper()):
        return word
    if "http" in word or "@" in word or "/" in word:
        return word
    # Initial e -> э in Uzbek Cyrillic
    res = []
    i = 0
    if word.startswith("e"):
        res.append("э")
        i = 1
    elif word.startswith("E"):
        res.append("Э")
        i = 1
    while i < len(word):
        matched = False
        for lat, cyr in DIGRAPHS:
            if word.startswith(lat, i):
                res.append(cyr)
                i += len(lat)
                matched = True
                break
        if not matched:
            ch = word[i]
            res.append(SINGLE.get(ch, ch))
            i += 1
    return "".join(res)


def latin_to_cyrillic_uz(text: str) -> str:
    if not text:
        return text
    # Split preserving whitespace and punctuation tokens
    parts = re.split(r"([A-Za-zÖöĞğŞşÇçʼ'ʻ’‘]+)", text)
    out = []
    for p in parts:
        if p and re.match(r"^[A-Za-zÖöĞğŞşÇçʼ'ʻ’‘]+$", p):
            out.append(_translit_word(p))
        else:
            out.append(p)
    return "".join(out)
