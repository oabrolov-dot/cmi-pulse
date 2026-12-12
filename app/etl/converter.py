"""
Конвертация единиц и расчёт долей (раздел 5 ТЗ) + обработка статусов (раздел 6 ТЗ).
"""
from typing import Optional, Tuple

# Базовая таблица коэффициентов (синхронизируется с таблицей conversion_factors в БД)
DEFAULT_FACTORS = [
    ("Li", "LCE (Li2CO3)", 5.323, "Отраслевой стандарт для лития", "Industry standard for lithium", "Litiy uchun sanoat standarti"),
    ("Li2CO3", "Li", 0.1879, "Обратный к LCE", "Inverse to LCE", "LCE ga teskari"),
    ("Li2O", "Li", 0.4646, "Содержание в сподуменовых концентратах", "Content in spodumene concentrates", "Spodumen konsentratidagi tarkib"),
    ("LiOH·H2O", "Li", 0.1654, "Гидроксид лития", "Lithium hydroxide", "Litiy gidroksidi"),
    ("Spodumene SC6 (6% Li2O)", "LCE", 0.148, "Через Li2O", "Via Li2O", "Li2O orqali"),
    ("short ton", "t", 0.9072, "Единицы USGS", "USGS units", "USGS birliklari"),
    ("pound (lb)", "t", 0.000454, "Цены и торговля США", "US prices and trade", "AQŞ narxlari va savdosi"),
    ("troy ounce", "kg", 0.0311, "Платиноиды", "Platinum group metals", "Platina guruhi metallari"),
    ("kg", "t", 0.001, "Торговые объёмы Comtrade netWgt", "Comtrade netWgt trade volumes", "Comtrade netWgt savdo hajmi"),
]


def convert_to_element_mass(
    m_product: Optional[float],
    grade: Optional[float],
    k_stoich: float = 1.0,
    unit_factor: float = 1.0,
) -> Tuple[Optional[float], str]:
    """
    Формула: m_element = m_product * grade * k_stoich
    Если grade неизвестен (None), значение не пересчитывается и помечается 'unconverted'.
    """
    if m_product is None:
        return None, "na"
    if grade is None:
        return None, "unconverted"
    return round(m_product * unit_factor * grade * k_stoich, 4), "ok"


def compute_share_pct(value: Optional[float], world_total: Optional[float], status: str) -> Optional[float]:
    """
    Доля считается только для ok, zero, estimated и при положительном world_total.
    Withheld, na, below, unconverted никогда не входят в суммы и доли.
    """
    if status not in ("ok", "zero", "estimated"):
        return None
    if value is None or world_total is None or world_total <= 0:
        return None
    return round((value / world_total) * 100.0, 2)


def parse_raw_value(raw_val: object) -> Tuple[Optional[float], str, Optional[float]]:
    """
    Преобразует сырое значение из USGS/IEA/Comtrade в (число, статус, порог).
    - 'W' -> (None, 'withheld', None)
    - 'NA' / '' / None / '--' -> (None, 'na', None)
    - '0' / 0 -> (0.0, 'zero', None)
    - '< 100' -> (None, 'below', 100.0)
    - '1234e' -> (1234.0, 'estimated', None)
    """
    if raw_val is None:
        return None, "na", None
    if isinstance(raw_val, (int, float)):
        if raw_val == 0:
            return 0.0, "zero", None
        return float(raw_val), "ok", None
    s = str(raw_val).strip()
    if s in ("—", "–", "-"):
        return 0.0, "zero", None
    if not s or s.upper() in ("NA", "N/A", "--", "NONE", "NULL"):
        return None, "na", None
    if s.upper() == "W" or s.lower() == "withheld":
        return None, "withheld", None
    if s.startswith("<"):
        num_str = s[1:].strip().replace(",", "").replace(" ", "")
        try:
            return None, "below", float(num_str)
        except ValueError:
            return None, "na", None
    if s.lower().endswith("e"):
        num_str = s[:-1].strip().replace(",", "").replace(" ", "")
        try:
            val = float(num_str)
            return val, "estimated", None
        except ValueError:
            return None, "na", None
    try:
        val = float(s.replace(",", "").replace(" ", ""))
        if val == 0:
            return 0.0, "zero", None
        return val, "ok", None
    except ValueError:
        return None, "unconverted", None
