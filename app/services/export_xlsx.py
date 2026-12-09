"""
Генератор .xlsx выгрузок (раздел 9 ТЗ):
- 4 листа: Data, Metadata, Sources, Notes
- Числа — числовыми ячейками с форматом, Withheld и NA — текстом в колонке status, ячейка value пустая
- Заголовки колонок — на английском; названия стран и минералов — на языке интерфейса
- Лимит 100 000 строк; кеширование на сервере до следующего обновления данных.
"""
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import openpyxl
from openpyxl.styles import Font, PatternFill

from app.config import XLSX_CACHE_DIR, XLSX_MAX_ROWS
from app.db import db_session
from app.services.stats import get_allowed_mineral_ids


def _safe_cell(val):
    """Защита от CSV/Formula injection: строковые ячейки не начинаются с = + - @."""
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@"):
        return "'" + val
    return val


def _build_rows(
    conn,
    lang: str,
    mineral_id: Optional[str] = None,
    country_iso3: Optional[str] = None,
    compare_pair: Optional[List[str]] = None,
    stage: Optional[str] = None,
    year: Optional[int] = None,
    lists: str = "",
    mode: str = "any",
) -> List[Dict[str, Any]]:
    lang_col = "uz" if lang == "uz-cyrl" else (lang if lang in ("en", "ru", "uz") else "ru")
    allowed = get_allowed_mineral_ids(conn, lists, mode)

    sql = """
        SELECT s.*, c.name_en AS c_en, c.name_ru AS c_ru, c.name_uz AS c_uz,
               m.name_en AS m_en, m.name_ru AS m_ru, m.name_uz AS m_uz
        FROM stage_stats s
        JOIN countries c ON c.iso3 = s.country_iso3
        JOIN minerals m ON m.id = s.mineral_id
        WHERE 1=1
    """
    params: list = []
    if mineral_id and mineral_id != "all":
        sql += " AND s.mineral_id = ?"
        params.append(mineral_id)
    if country_iso3:
        sql += " AND s.country_iso3 = ?"
        params.append(country_iso3.upper())
    if compare_pair and len(compare_pair) == 2:
        sql += " AND s.country_iso3 IN (?, ?)"
        params.extend([compare_pair[0].upper(), compare_pair[1].upper()])
    if stage and stage != "all":
        sql += " AND s.stage = ?"
        params.append(stage)
    if year and year > 0:
        sql += " AND s.year = ?"
        params.append(year)
    sql += " ORDER BY s.mineral_id, s.stage, s.year DESC, s.share_pct DESC"

    rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        if allowed is not None and r["mineral_id"] not in allowed:
            continue
        status_text = {
            "withheld": "W",
            "na": "NA",
            "estimated": "e",
            "below": "<",
            "zero": "zero",
            "unconverted": "unconverted",
            "ok": "ok",
        }.get(r["status"], r["status"])

        val = None if r["status"] in ("withheld", "na", "below", "unconverted") else r["value"]
        out.append({
            "country_iso3": r["country_iso3"],
            "country_name": r[f"c_{lang_col}"],
            "mineral": r[f"m_{lang_col}"],
            "stage": r["stage"],
            "year": int(r["year"]),
            "value": float(val) if val is not None else None,
            "unit": r["unit"],
            "status": status_text,
            "source": r["source"],
            "source_year": int(r["source_year"]),
            "original_value": r["original_value"],
            "original_unit": r["original_unit"],
        })
    return out


def generate_xlsx(
    page: str,
    lang: str = "ru",
    mineral_id: Optional[str] = None,
    country_iso3: Optional[str] = None,
    compare_pair: Optional[List[str]] = None,
    stage: Optional[str] = None,
    year: Optional[int] = None,
    lists: str = "",
    mode: str = "any",
    view_url: str = "",
) -> Path:
    if lang not in ("en", "ru", "uz", "uz-cyrl"):
        lang = "ru"

    with db_session() as conn:
        snap_row = conn.execute("SELECT MAX(snapshot_version) AS v FROM stage_stats").fetchone()
        snapshot = snap_row["v"] if snap_row and snap_row["v"] else datetime.now(timezone.utc).strftime("%Y-%m-%d")

        cache_key = hashlib.sha256(
            f"{page}|{lang}|{mineral_id}|{country_iso3}|{compare_pair}|{stage}|{year}|{lists}|{mode}|{snapshot}".encode()
        ).hexdigest()[:16]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filters_slug = "-".join(filter(None, [country_iso3, "-".join(compare_pair) if compare_pair else "", mineral_id, stage, str(year) if year else ""])) or "all"
        filename = f"cmi-pulse_{page}_{filters_slug}_{today}_{cache_key}.xlsx"
        out_path = XLSX_CACHE_DIR / filename
        if out_path.exists():
            return out_path

        rows = _build_rows(conn, lang, mineral_id, country_iso3, compare_pair, stage, year, lists, mode)
        if len(rows) > XLSX_MAX_ROWS:
            raise ValueError("ROW_LIMIT_EXCEEDED")

        factors = [dict(r) for r in conn.execute("SELECT from_unit, to_unit, factor, comment_en FROM conversion_factors").fetchall()]

    wb = openpyxl.Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1A2332")

    # 1. Data sheet
    ws_data = wb.active
    ws_data.title = "Data"
    headers = [
        "country_iso3", "country_name", "mineral", "stage", "year",
        "value", "unit", "status", "source", "source_year", "original_value", "original_unit",
    ]
    ws_data.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws_data.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill

    for r in rows:
        ws_data.append([_safe_cell(r[h]) for h in headers])
        row_num = ws_data.max_row
        if r["value"] is not None:
            ws_data.cell(row=row_num, column=6).number_format = "#,##0.##"

    # 2. Metadata sheet
    ws_meta = wb.create_sheet("Metadata")
    ws_meta.append(["Key", "Value"])
    for k, v in [
        ("exported_at", datetime.now(timezone.utc).isoformat()),
        ("view_url", view_url or "/"),
        ("lists_filter", lists or "all"),
        ("lists_mode", mode),
        ("stage_filter", stage or "all"),
        ("mineral_filter", mineral_id or "all"),
        ("language", lang),
        ("snapshot_version", snapshot),
        ("row_count", len(rows)),
    ]:
        ws_meta.append([k, str(v)])

    # 3. Sources sheet
    ws_src = wb.create_sheet("Sources")
    ws_src.append(["Source", "URL", "License / Terms"])
    ws_src.append(["USGS Mineral Commodity Summaries", "https://www.usgs.gov/centers/national-minerals-information-center", "Public domain (U.S. Geological Survey)"])
    ws_src.append(["IEA Critical Minerals Data Explorer", "https://www.iea.org/data-and-statistics/data-tools/critical-minerals-data-explorer", "IEA Terms of Use — attribution required"])
    ws_src.append(["UN Comtrade", "https://comtradeplus.un.org/", "UN Data Terms of Use"])
    ws_src.append(["WTO Stats / OECD", "https://stats.wto.org/", "WTO Open Data"])
    ws_src.append(["EU RMIS (CRMA)", "https://rmis.jrc.ec.europa.eu/", "European Commission JRC Open Data"])

    # 4. Notes sheet
    ws_notes = wb.create_sheet("Notes")
    ws_notes.append(["Category", "Code / Unit", "Description"])
    for cat, code, desc in [
        ("Status", "W", "Withheld to avoid disclosing company proprietary data (excluded from totals/shares)"),
        ("Status", "NA", "Not available / not published by source (excluded from totals/shares)"),
        ("Status", "e", "Estimated value reported by source"),
        ("Status", "<", "Below reporting threshold"),
        ("Status", "zero", "Reported zero production/processing"),
    ]:
        ws_notes.append([cat, code, desc])
    for f in factors:
        ws_notes.append(["Conversion", f"{f['from_unit']} -> {f['to_unit']}", f"Factor: {f['factor']} ({f['comment_en']})"])

    wb.save(str(out_path))
    return out_path
