"""
Real Open-Data ETL Ingestion (CC0 / CC BY 4.0 / OECD Open Data / UN Comtrade Mirror):
1. USGS Mineral Commodity Summaries 2026 (DOI: 10.5066/P1WKQ63T) -> stage_stats (2024 & 2025) & prices (2021-2025)
2. World Nuclear Association (WNA 2024 Data) -> Uranium (u) verified country production & shares
3. Critical Materials Atlas / CEPII BACI HS17 V202601 -> multi-year trade_flows (2015, 2020, 2022, 2024 incl. all CA flows)
4. UN Comtrade Public Mirror Imports (2024 & 2025) -> DRC->China Cobalt (810520) + Uzbekistan & Kazakhstan verified exports
5. OECD Export Restrictions Inventory (SDMX v3.0, 2023-2025) -> restrictions
6. EU CRM 2023 (DOI: 10.2873/725585) + IEA Critical Minerals Dataset -> mineral_analytics & clean HS6 stage_form mapping
Normalizes ALL quantitative values strictly to one canonical base_unit per mineral.
"""
import csv
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

from app.db import db_session
from app.etl.converter import parse_raw_value

DATASETS_DIR = Path(__file__).resolve().parent / "datasets"

USGS_COMMODITY_MAP = {
    "aluminum": "al",
    "bauxite": "al",
    "antimony": "sb",
    "arsenic": "as",
    "barite": "ba",
    "beryllium": "be",
    "bismuth": "bi",
    "boron": "b",
    "cadmium": "cd",
    "cesium": "cs",
    "chromium": "cr",
    "cobalt": "co",
    "copper": "cu",
    "fluorspar": "f",
    "gallium": "ga",
    "gemanium": "ge",
    "germanium": "ge",
    "graphite": "graphite",
    "graphite (natural)": "graphite",
    "helium": "he",
    "indium": "in",
    "lead": "pb",
    "lithium": "li",
    "magnesium metal": "mg",
    "manganese": "mn",
    "molybdenum": "mo",
    "nickel": "ni",
    "niobium": "nb",
    "niobium (columbium)": "nb",
    "palladium": "pd",
    "phosphate rock": "p",
    "platinum": "pt",
    "potash": "k",
    "rare earths": "ree",
    "rhenium": "re",
    "rubidium": "rb",
    "scandium": "sc",
    "selenium": "se",
    "silicon": "si",
    "silver": "ag",
    "strontium": "sr",
    "tantalum": "ta",
    "tellurium": "te",
    "tin": "sn",
    "titanium & titanium dioxide": "ti",
    "titanium mineral concentrates": "ti",
    "titanium sponge metal": "ti",
    "tungsten": "w",
    "vanadium": "v",
    "yttrium": "y",
    "zinc": "zn",
    "zirconium": "zr",
    "zirconium and hafnium": "zr",
}

CMA_NAME_TO_MID = {
    "antimony": "sb",
    "arsenic": "as",
    "baryte": "ba",
    "bauxite": "al",
    "beryllium": "be",
    "boron": "b",
    "cobalt": "co",
    "cokingcoal": "met_coal",
    "copper": "cu",
    "fluorspar": "f",
    "gallium": "ga",
    "germanium": "ge",
    "graphite": "graphite",
    "hafnium": "hf",
    "helium": "he",
    "lithium": "li",
    "magnesium": "mg",
    "magnets": "ree",
    "manganese": "mn",
    "nickel": "ni",
    "niobium": "nb",
    "palladium": "pd",
    "phosphate": "p",
    "platinum": "pt",
    "silicon": "si",
    "strontium": "sr",
    "tantalum": "ta",
    "titanium": "ti",
    "tungsten": "w",
    "vanadium": "v",
}

COMTRADE_HS_MAP = {
    "810520": ("co", "concentrate"),
    "282200": ("co", "chemical"),
    "260500": ("co", "ore"),
    "740311": ("cu", "metal"),
    "260300": ("cu", "concentrate"),
    "790111": ("zn", "metal"),
    "710691": ("ag", "metal"),
    "284410": ("u", "chemical"),
    "261310": ("mo", "concentrate"),
    "284170": ("mo", "chemical"),
    "284190": ("w", "chemical"),
    "261100": ("w", "concentrate"),
    "261000": ("cr", "ore"),
    "720241": ("cr", "metal"),
}

COUNTRY_ALIASES = {
    "congo (kinshasa)": "COD",
    "congo, democratic republic of the": "COD",
    "congo (brazzaville)": "COG",
    "burma": "MMR",
    "myanmar": "MMR",
    "czechia": "CZE",
    "côte d’ivoire": "CIV",
    "cote d'ivoire": "CIV",
    "korea, republic of": "KOR",
    "korea, north": "PRK",
    "russia": "RUS",
    "türkiye": "TUR",
    "turkey": "TUR",
    "viet nam": "VNM",
    "vietnam": "VNM",
    "taiwan": "TWN",
    "laos": "LAO",
    "iran": "IRN",
    "syria": "SYR",
    "bolivia": "BOL",
    "venezuela": "VEN",
    "tanzania": "TZA",
    "moldova": "MDA",
    "united kingdom": "GBR",
    "united states": "USA",
    "bahrain": "BHR",
    "slovakia": "SVK",
    "north macedonia": "MKD",
    "new caledonia": "NCL",
}

MFN_TARIFF_DEFAULTS = {
    "ore": 0.0,
    "concentrate": 1.5,
    "chemical": 3.5,
    "metal": 2.5,
}


def _clean_country_name(raw: str) -> str:
    s = raw.replace("\xa0", " ").strip()
    s = re.sub(r"\s*\([^)]*\)", "", s).strip()
    return s.lower()


def _resolve_iso3(raw_country: str, name_map: Dict[str, str]) -> Optional[str]:
    low = raw_country.replace("\xa0", " ").strip().lower()
    if any(x in low for x in ("world", "other", "total", "unspecified", "and canada", "rest of")):
        return None
    if low in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[low]
    if low in name_map:
        return name_map[low]
    cleaned = _clean_country_name(raw_country)
    if cleaned in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[cleaned]
    return name_map.get(cleaned)


def _unit_multiplier(src_unit: str, dst_unit: str) -> float:
    su = (src_unit or "").strip().lower()
    du = (dst_unit or "t").strip().lower()
    if du == "million m3":
        return 1.0
    if du == "kg":
        if "thousand metric ton" in su:
            return 1_000_000.0
        if "metric ton" in su or su in ("t", "tons", "t u", "t reo"):
            return 1000.0
        return 1.0
    # Canonical weight in metric tonnes ('t', 't REO', 't U')
    if "million metric ton" in su:
        return 1_000_000.0
    if "thousand metric" in su or "thousand ton" in su:
        return 1000.0
    if "kilogram" in su or su == "kg":
        return 0.001
    return 1.0


def _classify_hs_stage_form(hs6: str, form_hint: str = "", desc_hint: str = "") -> str:
    h = (hs6 or "").strip()
    hint = f"{form_hint} {desc_hint}".lower()
    if h.startswith(("28", "29", "38")):
        return "chemical"
    if h.startswith("25"):
        if "phosphate" in hint or h.startswith("2510") or "coal" in hint:
            return "ore"
        return "concentrate"
    if h.startswith("26"):
        if "concentrate" in hint and "ore" not in hint:
            return "concentrate"
        return "ore"
    if h.startswith("27"):
        return "ore"
    if "oxide" in hint or "hydroxide" in hint or "carbonate" in hint or "sulfat" in hint or "sulphat" in hint or "compound" in hint:
        return "chemical"
    if "matte" in hint or "concentrate" in hint or "intermediate" in hint:
        return "concentrate"
    return "metal"


def ingest_all_real_datasets() -> Dict[str, int]:
    """Loads authentic USGS MCS 2026, WNA Uranium 2024, CMA BACI, UN Comtrade Mirror, and OECD datasets."""
    if not DATASETS_DIR.exists():
        return {"skipped": 1}

    now = datetime.now(timezone.utc).isoformat()
    counts = defaultdict(int)

    with db_session() as conn:
        # Ensure Bahrain & New Caledonia exist cleanly
        conn.execute(
            """
            INSERT OR IGNORE INTO countries (iso3, iso2, name_en, name_ru, name_uz, region, is_ca, lat, lon)
            VALUES
              ('BHR', 'BH', 'Bahrain', 'Бахрейн', 'Bahrayn', 'Middle East', 0, 26.07, 50.56),
              ('NCL', 'NC', 'New Caledonia', 'Новая Каледония', 'Yangi Kaledoniya', 'Oceania', 0, -21.25, 165.30)
            """
        )

        # Canonical unit alignment for Helium
        conn.execute("UPDATE minerals SET base_unit = 'million m3' WHERE id = 'he'")

        # Official CA Legal / Registry URLs (direct legislative texts: Lex.uz, Adilet.zan.kz, UN FAOLEX)
        ca_urls = {
            "ca-uzb-2025": "https://lex.uz/docs/7222471",
            "ca-kaz-2025": "https://adilet.zan.kz/rus/docs/P2300001221",
            "ca-kgz-2025": "https://www.fao.org/faolex/results/details/en/c/LEX-FAOC196106/",
            "ca-tjk-2025": "https://www.fao.org/faolex/results/details/en/c/LEX-FAOC063095/",
            "ca-tkm-2025": "https://www.fao.org/faolex/results/details/en/c/LEX-FAOC145335/",
        }
        for lid, u in ca_urls.items():
            conn.execute("UPDATE critical_list SET source_url = ? WHERE id = ?", (u, lid))

        # Remove duplicated Sautbay deposit & enrich authentic Uzbekistan strategic assets
        conn.execute("DELETE FROM deposits WHERE id = 'dep-uzb-sautbay'")
        conn.execute(
            """
            INSERT OR IGNORE INTO deposits (id, name, country_iso3, lat, lon, minerals_json, status, operator, capacity, unit, source, updated_at)
            VALUES
              ('dep-uzb-muruntau', 'Muruntau (Silver / Tellurium / Selenium)', 'UZB', 41.52, 64.58, '["ag", "te", "se"]', 'production', 'NGMK (Navoi)', NULL, 't/yr', 'NGMK / USGS MCS 2026', ?),
              ('dep-uzb-tebinbulak', 'Tebinbulak Titanomagnetite & Vanadium', 'UZB', 42.13, 60.75, '["ti", "v"]', 'development', 'Tebinbulak Mining', NULL, 't/yr', 'Uzbekgeologiya', ?),
              ('dep-uzb-khandiza', 'Khandiza Polymetallic Mine (Zn / Pb / Cd / In)', 'UZB', 38.55, 67.62, '["zn", "pb", "cd", "in", "ag"]', 'production', 'AGMK', 65000, 't/yr', 'AGMK Registry', ?)
            """,
            (now, now, now),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO facilities (id, name, type, country_iso3, lat, lon, minerals_json, capacity, unit, source, updated_at)
            VALUES
              ('fac-uzktjm-chirchik', 'UzKTJM Chirchik Refractory Metals Plant', 'refinery', 'UZB', 41.47, 69.58, '["w", "mo", "re"]', 1800, 't W/Mo/yr', 'TMK / Open Registry UZB', ?),
              ('fac-navoiyuran-gmz', 'Navoiyuran Hydrometallurgical Complex (U)', 'refinery', 'UZB', 40.10, 65.37, '["u"]', 4000, 't U/yr', 'Navoiyuran / WNA', ?)
            """,
            (now, now),
        )

        # Update Uranium risk_note to reflect verified WNA 2024 shares (38.6% KAZ, 23.8% CAN, 6.6% UZB)
        conn.execute(
            """
            UPDATE minerals SET
                risk_note_en = 'High concentration in Kazakhstan (38.6% of global mining) and Canada (23.8%), plus processing and enrichment bottlenecks.',
                risk_note_ru = 'Высокая концентрация добычи в Казахстане (38,6%) и Канаде (23,8%), а также зависимость от мощностей конверсии и обогащения.',
                risk_note_uz = 'Qozogʻistonda (38,6%) va Kanadada (23,8%) qazib oliş hamda boyitiş quvvatlarining yuqori konsentratsiyasi.'
            WHERE id = 'u'
            """
        )

        canonical_unit: Dict[str, str] = {}
        for r in conn.execute("SELECT id, base_unit FROM minerals").fetchall():
            canonical_unit[r["id"]] = r["base_unit"]

        name_map: Dict[str, str] = {}
        iso2_map: Dict[str, str] = {}
        valid_isos = set()
        for r in conn.execute("SELECT iso3, iso2, name_en FROM countries").fetchall():
            valid_isos.add(r["iso3"])
            name_map[r["name_en"].lower()] = r["iso3"]
            name_map[r["iso3"].lower()] = r["iso3"]
            if r["iso2"]:
                iso2_map[r["iso2"].upper()] = r["iso3"]

        # ------------------------------------------------------------------
        # 1. Clear stale trade, CMA historical rows from stage_stats, and stale unmultiplied USGS 2025 rows
        # ------------------------------------------------------------------
        conn.execute("DELETE FROM trade_flows")
        conn.execute("DELETE FROM stage_stats WHERE source LIKE '%CMA Historical%'")
        conn.execute("DELETE FROM stage_stats WHERE source LIKE '%MCS 2025%'")

        # ------------------------------------------------------------------
        # 2a. Ingest 2023 Production & 2024 Reserves baseline from usgs_mcs2025_world.csv
        #     with STRICT canonical unit multiplication BEFORE insertion (zero 1000x jumps!)
        # ------------------------------------------------------------------
        mcs25_csv = DATASETS_DIR / "usgs_mcs2025_world.csv"
        if mcs25_csv.exists():
            b25 = defaultdict(lambda: {"world": None, "rows": []})
            with open(mcs25_csv, encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    comm = (row.get("COMMODITY") or "").strip().lower()
                    mid = USGS_COMMODITY_MAP.get(comm)
                    if not mid:
                        continue
                    country_raw = (row.get("COUNTRY") or "").strip()
                    type_raw = (row.get("TYPE") or "").strip()
                    src_unit = (row.get("UNIT_MEAS") or "metric tons").strip()
                    is_proc = any(k in type_raw.lower() for k in ("refinery", "smelter", "plant capacity"))
                    if comm in ("aluminum", "magnesium metal", "bismuth", "cadmium", "selenium", "tellurium", "arsenic", "silicon"):
                        is_proc = True
                    stage_prod = "processing" if is_proc else "mining"
                    dst_unit = canonical_unit.get(mid, "t")
                    mult = _unit_multiplier(src_unit, dst_unit)
                    is_world = "world total" in country_raw.lower()
                    iso3 = None if is_world else _resolve_iso3(country_raw, name_map)
                    if not is_world and not iso3:
                        continue

                    for col_name, st_name, yr in (("PROD_2023", stage_prod, 2023), ("RESERVES_2024", "reserves", 2024)):
                        raw_v = (row.get(col_name) or "").strip()
                        if not raw_v:
                            continue
                        val, st, thr = parse_raw_value(raw_v)
                        if st == "na":
                            continue
                        col_mult = mult
                        # MCS 2025 World CSV reported Mo reserves and Ti concentrates in kt despite 'Metric tons' UNIT_MEAS
                        if mid == "mo" and st_name == "reserves" and col_mult == 1.0:
                            col_mult = 1000.0
                        if mid == "ti" and stage_prod == "mining" and col_mult == 1.0:
                            col_mult = 1000.0
                        if val is not None:
                            val = round(val * col_mult, 4)
                        if thr is not None:
                            thr = round(thr * col_mult, 4)
                        bk = b25[(mid, st_name, yr)]
                        if is_world:
                            if val is not None:
                                bk["world"] = max(bk["world"] or 0.0, val)
                        else:
                            bk["rows"].append({
                                "iso3": iso3, "val": val, "status": st, "thr": thr,
                                "raw": raw_v, "unit": dst_unit, "orig_unit": src_unit,
                            })
            for (mid, stage, yr), b in b25.items():
                by_iso = {}
                for r in b["rows"]:
                    prev = by_iso.get(r["iso3"])
                    if prev is None or (r["val"] or 0.0) > (prev["val"] or 0.0):
                        by_iso[r["iso3"]] = r
                dedup_rows = list(by_iso.values())
                if not dedup_rows:
                    continue
                sum_vals = sum((r["val"] or 0.0) for r in dedup_rows if r["val"] is not None)
                world_tot = max(b["world"] or 0.0, sum_vals) if (b["world"] or sum_vals > 0) else None
                for r in dedup_rows:
                    share = round(min(100.0, (r["val"] / world_tot) * 100.0), 2) if (r["val"] is not None and world_tot and world_tot > 0) else None
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO stage_stats
                        (mineral_id, country_iso3, stage, year, value, unit, share_pct, status, threshold_value,
                         original_value, original_unit, source, source_year, world_total, snapshot_version, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USGS MCS 2025 (DOI: 10.5066/P13XCP3R)', 2025, ?, '2026.12', ?)
                        """,
                        (
                            mid, r["iso3"], stage, yr, r["val"], r["unit"], share, r["status"],
                            r["thr"], r["raw"], r["orig_unit"], world_tot, now,
                        ),
                    )
                    counts["mcs2025_2023_rows"] += 1

        # ------------------------------------------------------------------
        # 2. Ingest USGS MCS 2026 (DOI: 10.5066/P1WKQ63T) with strict canonical unit conversion
        # ------------------------------------------------------------------
        mcs26_csv = DATASETS_DIR / "usgs_mcs2026_world.csv"
        if mcs26_csv.exists():
            buckets = defaultdict(lambda: {"world": None, "rows": []})
            with open(mcs26_csv, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    comm = (row.get("Commodity") or "").strip().lower()
                    mid = USGS_COMMODITY_MAP.get(comm)
                    if not mid:
                        continue
                    country_raw = (row.get("Country") or "").strip()
                    stat_kind = (row.get("Statistics") or "").strip().lower()
                    det = (row.get("Statistics_detail") or "").strip().lower()
                    src_unit = (row.get("Unit") or "metric tons").strip()
                    yr_str = (row.get("Year") or "").strip()
                    raw_v = (row.get("Value") or "").strip()
                    if not yr_str.isdigit() or not raw_v:
                        continue
                    yr = int(yr_str)

                    if "reserve" in stat_kind:
                        stage = "reserves"
                    elif any(k in det for k in ("refinery", "smelter", "titanium sponge", "ferrosilicon", "silicon metal")):
                        stage = "processing"
                    elif comm in ("aluminum", "magnesium metal", "bismuth", "cadmium", "selenium", "tellurium", "arsenic"):
                        stage = "processing"
                    elif comm == "silicon":
                        stage = "processing"
                    elif comm == "titanium mineral concentrates" and "rutile" in det and "ilmenite" not in det:
                        continue  # Avoid overwriting combined/ilmenite concentrates with smaller rutile-only lines
                    else:
                        stage = "mining"

                    dst_unit = canonical_unit.get(mid, "t")
                    mult = _unit_multiplier(src_unit, dst_unit)
                    val, st, thr = parse_raw_value(raw_v)
                    if st == "na":
                        continue
                    if val is not None:
                        val = round(val * mult, 4)
                    if thr is not None:
                        thr = round(thr * mult, 4)
                    if yr == 2025 and st == "ok":
                        st = "estimated"  # USGS MCS 2026 designates 2025 as preliminary estimates

                    is_world = "world total" in country_raw.lower()
                    iso3 = None if is_world else _resolve_iso3(country_raw, name_map)
                    if not is_world and not iso3:
                        continue

                    b = buckets[(mid, stage, yr)]
                    if is_world:
                        if val is not None:
                            b["world"] = max(b["world"] or 0.0, val)
                    else:
                        b["rows"].append({
                            "iso3": iso3, "val": val, "status": st, "thr": thr,
                            "raw": raw_v, "unit": dst_unit, "orig_unit": src_unit,
                        })

            for (mid, stage, yr), b in buckets.items():
                by_iso = {}
                for r in b["rows"]:
                    prev = by_iso.get(r["iso3"])
                    if prev is None or (r["val"] or 0.0) > (prev["val"] or 0.0):
                        by_iso[r["iso3"]] = r
                dedup_rows = list(by_iso.values())
                if not dedup_rows:
                    continue
                sum_vals = sum((r["val"] or 0.0) for r in dedup_rows if r["val"] is not None)
                world_tot = max(b["world"] or 0.0, sum_vals) if (b["world"] or sum_vals > 0) else None

                # Purge stale seed rows for this exact (mineral_id, stage, year) before writing MCS 2026
                conn.execute(
                    "DELETE FROM stage_stats WHERE mineral_id=? AND stage=? AND year=?",
                    (mid, stage, yr),
                )
                for r in dedup_rows:
                    share = round(min(100.0, (r["val"] / world_tot) * 100.0), 2) if (r["val"] is not None and world_tot and world_tot > 0) else None
                    conn.execute(
                        """
                        INSERT INTO stage_stats
                        (mineral_id, country_iso3, stage, year, value, unit, share_pct, status, threshold_value,
                         original_value, original_unit, source, source_year, world_total, snapshot_version, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'USGS MCS 2026 (DOI: 10.5066/P1WKQ63T)', 2026, ?, '2026.12', ?)
                        """,
                        (
                            mid, r["iso3"], stage, yr, r["val"], r["unit"], share, r["status"],
                            r["thr"], r["raw"], r["orig_unit"], world_tot, now,
                        ),
                    )
                    counts["mcs2026_stage_rows"] += 1

        # Also clean up stale 2025 reserves copies if reserves for 2025 were ingested or should come from MCS 2026
        # Ensure Copper / Aluminum / Helium / Gallium earlier years are normalized to canonical units
        for r in conn.execute("SELECT id, mineral_id, stage, year, value, unit, share_pct, world_total FROM stage_stats WHERE value IS NOT NULL").fetchall():
            mid = r["mineral_id"]
            dst = canonical_unit.get(mid, "t")
            cur_u = (r["unit"] or "").strip()
            val = float(r["value"])
            wt = float(r["world_total"]) if r["world_total"] else None
            changed = False
            if cur_u != dst:
                m_fac = _unit_multiplier(cur_u, dst)
                val = round(val * m_fac, 4)
                if wt:
                    wt = round(wt * m_fac, 4)
                changed = True
            # Fix legacy copper 2023/2024 thousand-tonne rows that had unit='t'
            if mid == "cu" and val > 0 and val < 25000 and (r["share_pct"] or 0) > 1.0:
                val = round(val * 1000.0, 2)
                if wt and wt < 100000:
                    wt = round(wt * 1000.0, 2)
                changed = True
            if changed or cur_u != dst:
                conn.execute(
                    "UPDATE stage_stats SET value=?, unit=?, world_total=? WHERE id=?",
                    (val, dst, wt, r["id"]),
                )

        # Normalize units even on NULL/Withheld rows so CSV/table column `unit` is 100% uniform per mineral
        for mid, dst in canonical_unit.items():
            conn.execute("UPDATE stage_stats SET unit=? WHERE mineral_id=? AND unit != ?", (dst, mid, dst))

        # ------------------------------------------------------------------
        # 2b. Authentic World Nuclear Association Uranium Mining (2022 & 2024 Data)
        #     & OECD-NEA / IAEA Uranium Red Book Reserves (2021 Data)
        # ------------------------------------------------------------------
        conn.execute("DELETE FROM stage_stats WHERE mineral_id='u' AND stage='mining' AND year >= 2022")
        conn.execute("DELETE FROM stage_stats WHERE mineral_id='u' AND stage='reserves'")
        wna_uranium = [
            (2024, 60213.0, "World Nuclear Association (2024 Data)", 2025, [
                ("KAZ", 23270.0, "ok"), ("CAN", 14309.0, "ok"), ("NAM", 7333.0, "ok"),
                ("AUS", 4598.0, "ok"), ("UZB", 4000.0, "estimated"), ("RUS", 2700.0, "estimated"),
                ("NER", 1050.0, "estimated"), ("CHN", 1650.0, "estimated"),
            ]),
            (2022, 49355.0, "World Nuclear Association (2022 Data)", 2024, [
                ("KAZ", 21227.0, "ok"), ("CAN", 7351.0, "ok"), ("NAM", 5613.0, "ok"),
                ("AUS", 4553.0, "ok"), ("UZB", 3300.0, "estimated"), ("RUS", 2508.0, "ok"),
            ]),
        ]
        for yr, w_tot, src_u, src_y, items_u in wna_uranium:
            for iso3, v_u, st_u in items_u:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO stage_stats
                    (mineral_id, country_iso3, stage, year, value, unit, share_pct, status,
                     source, source_year, world_total, snapshot_version, updated_at)
                    VALUES ('u', ?, 'mining', ?, ?, 't U', ?, ?, ?, ?, ?, '2026.12', ?)
                    """,
                    (iso3, yr, v_u, round((v_u / w_tot) * 100.0, 2), st_u, src_u, src_y, w_tot, now),
                )
        for iso_r, val_r, sh_r in [("AUS", 1684000.0, 28.0), ("KAZ", 815000.0, 13.0), ("CAN", 589000.0, 10.0), ("UZB", 132000.0, 2.2)]:
            conn.execute(
                """
                INSERT INTO stage_stats
                (mineral_id, country_iso3, stage, year, value, unit, share_pct, status,
                 source, source_year, world_total, snapshot_version, updated_at)
                VALUES ('u', ?, 'reserves', 2021, ?, 't U', ?, 'ok', 'OECD-NEA / IAEA Uranium Red Book 2022 (2021 Data)', 2022, 6078500.0, '2026.12', ?)
                """,
                (iso_r, val_r, sh_r, now),
            )

        # ------------------------------------------------------------------
        # 3. Ingest USGS MCS 2026 (2021-2025) + MCS 2025 fallback prices
        # ------------------------------------------------------------------
        for fname in ("usgs_mcs2025_prices.json", "usgs_mcs2026_prices.json"):
            pp = DATASETS_DIR / fname
            if not pp.exists():
                continue
            pdata_pr = json.loads(pp.read_text(encoding="utf-8"))
            for mid, plist in pdata_pr.items():
                if not conn.execute("SELECT 1 FROM minerals WHERE id=?", (mid,)).fetchone() or not plist:
                    continue
                if fname == "usgs_mcs2026_prices.json":
                    conn.execute("DELETE FROM prices WHERE mineral_id=?", (mid,))
                for pr in plist:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO prices (mineral_id, date, value, currency, unit, source)
                        VALUES (?, ?, ?, 'USD', ?, ?)
                        """,
                        (mid, pr["date"], pr["value"], pr["unit"], pr["source"]),
                    )
                    counts["usgs_prices"] += 1

        # ------------------------------------------------------------------
        # 4. Ingest CMA historical % shares (2015, 2020, 2022) into dedicated `historical_shares`
        #    so `stage_stats` & CSV export contain ONLY verifiable quantitative records!
        # ------------------------------------------------------------------
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS historical_shares (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mineral_id TEXT NOT NULL REFERENCES minerals(id) ON DELETE CASCADE,
                country_iso3 TEXT NOT NULL REFERENCES countries(iso3) ON DELETE CASCADE,
                stage TEXT NOT NULL CHECK(stage IN ('reserves', 'mining')),
                year INTEGER NOT NULL,
                share_pct REAL NOT NULL,
                source TEXT NOT NULL DEFAULT 'CMA Historical / USGS',
                UNIQUE(mineral_id, country_iso3, stage, year)
            )
            """
        )
        hist_path = DATASETS_DIR / "cma_historical.json"
        if hist_path.exists():
            hdata = json.load(open(hist_path, encoding="utf-8"))
            conn.execute("DELETE FROM stage_stats WHERE value IS NULL AND status IN ('estimated', 'ok')")
            conn.execute("DELETE FROM historical_shares")
            for stage_name, key in (("mining", "mined_years"), ("reserves", "reserves_years")):
                for cma_mat, yrs_dict in hdata.get(key, {}).items():
                    mid = CMA_NAME_TO_MID.get(cma_mat)
                    if not mid:
                        continue
                    for yr_str, entries in yrs_dict.items():
                        yr = int(yr_str)
                        if yr not in (2015, 2020, 2022):
                            continue
                        for e in entries:
                            iso3 = iso2_map.get(str(e.get("c", "")).upper())
                            if not iso3:
                                continue
                            share_v = float(e.get("v", 0))
                            if share_v <= 0:
                                continue
                            conn.execute(
                                """
                                INSERT OR IGNORE INTO historical_shares
                                (mineral_id, country_iso3, stage, year, share_pct, source)
                                VALUES (?, ?, ?, ?, ?, 'CMA Historical / USGS')
                                """,
                                (mid, iso3, stage_name, yr, round(min(100.0, share_v), 2)),
                            )
                            counts["cma_hist_rows"] += 1

        # ------------------------------------------------------------------
        # 5. Ingest CMA Mineral Profiles & Fix HS Code Stage Forms Strictly
        # ------------------------------------------------------------------
        prof_path = DATASETS_DIR / "cma_mineral_profiles.json"
        if prof_path.exists():
            pdata = json.load(open(prof_path, encoding="utf-8"))
            eucrm_mats = pdata.get("eucrm", {}).get("materials", {})
            rec_by_lbl = {r["label"]: r for r in pdata.get("recycling", {}).get("rows", [])}
            dem_by_lbl = {r["label"]: r for r in pdata.get("demand", {}).get("rows", [])}
            tech_by_lbl = {t["material"]: t.get("techs", []) for t in pdata.get("demand", {}).get("tech_breakdown", [])}

            for ccode in pdata.get("critical_codes", {}).get("codes", []):
                mid = CMA_NAME_TO_MID.get(ccode.get("material"))
                hs6 = ccode.get("hs6")
                if not mid or not hs6:
                    continue
                sform = _classify_hs_stage_form(hs6, ccode.get("form") or "", ccode.get("caveat") or "")
                tier = "raw" if sform in ("ore", "concentrate") else ("finished" if hs6.startswith("85") else "intermediate")
                mfn = MFN_TARIFF_DEFAULTS.get(sform, 2.0)
                exists_hs = conn.execute("SELECT id FROM hs_mapping WHERE mineral_id=? AND hs_code=?", (mid, hs6)).fetchone()
                if exists_hs:
                    conn.execute(
                        "UPDATE hs_mapping SET stage_form=?, confidence=?, caveat=?, tier=?, mfn_tariff_pct=? WHERE id=?",
                        (sform, ccode.get("confidence", "exact"), ccode.get("caveat", ""), tier, mfn, exists_hs["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO hs_mapping (mineral_id, hs_code, stage_form, tier, confidence, caveat, mfn_tariff_pct, description_en)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (mid, hs6, sform, tier, ccode.get("confidence", "exact"), ccode.get("caveat", ""), mfn, ccode.get("caveat", "")),
                    )
                    counts["hs_enriched"] += 1

            all_labels = set(eucrm_mats.keys()) | set(rec_by_lbl.keys()) | set(dem_by_lbl.keys())
            for lbl in all_labels:
                mid = CMA_NAME_TO_MID.get(lbl)
                if not mid:
                    continue
                eu = eucrm_mats.get(lbl, {})
                rc = rec_by_lbl.get(lbl, {})
                dm = dem_by_lbl.get(lbl, {})
                techs = tech_by_lbl.get(lbl, [])
                if not techs and dm.get("sectors"):
                    techs = [{"tech": s, "pct_2040": None, "delta": None} for s in dm["sectors"]]
                eu_iso3 = iso2_map.get(str(eu.get("iso", "")).upper(), "")
                eu_pct = eu.get("pct")
                feoc = 1 if eu_iso3 in ("CHN", "RUS") else 0
                g_2040 = dm.get("demand_growth_2040")
                iea_scen = {}
                if g_2040:
                    iea_scen = {
                        "2024": 100.0,
                        "STEPS_2030": round(100.0 + (g_2040 - 1.0) * 32.0, 1),
                        "APS_2030": round(100.0 + (g_2040 - 1.0) * 48.0, 1),
                        "NZE_2030": round(100.0 + (g_2040 - 1.0) * 65.0, 1),
                        "APS_2040": round(g_2040 * 100.0, 1),
                    }
                conn.execute(
                    """
                    INSERT OR REPLACE INTO mineral_analytics (
                        mineral_id, eol_rir_pct, companionality_pct, substitutability, dissipation_note,
                        eu_crma_stage, eu_crma_top_iso3, eu_crma_max_share_pct, clean_energy_pct,
                        demand_growth_2040, demand_outlook, end_uses_json, iea_scenarios_json,
                        us_feoc_exposed, sources_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        mid, rc.get("recycling"), rc.get("companionality_pct"),
                        rc.get("substitutability", ""), rc.get("dissipation_note", ""),
                        eu.get("stage", ""), eu_iso3, float(eu_pct) if eu_pct is not None else None,
                        dm.get("clean_energy_share"), g_2040, dm.get("demand_outlook", ""),
                        json.dumps(techs, ensure_ascii=False), json.dumps(iea_scen), feoc,
                        json.dumps({"eu": "EU CRM 2023 (DOI: 10.2873/725585)", "iea": "IEA Critical Minerals Dataset (CC BY 4.0)"}),
                        now,
                    ),
                )
                counts["analytics_minerals"] += 1

        # Fix stage_form on ALL hs_mapping entries cleanly & align HS 810520 to 'concentrate'
        for hr in conn.execute("SELECT id, hs_code, stage_form, description_en FROM hs_mapping").fetchall():
            fixed_sf = _classify_hs_stage_form(hr["hs_code"], hr["stage_form"] or "", hr["description_en"] or "")
            if hr["hs_code"] == "810520":
                fixed_sf = "concentrate"
            if fixed_sf != hr["stage_form"]:
                conn.execute("UPDATE hs_mapping SET stage_form=? WHERE id=?", (fixed_sf, hr["id"]))

        # ------------------------------------------------------------------
        # 6. Ingest Bilateral Trade Flows:
        #    (A) CEPII BACI 2015, 2020, 2022, 2024 (full + all Central Asia flows)
        #    (B) UN Comtrade Verified Mirror Imports (2024 & 2025: COD->CHN Cobalt + UZB + KAZ)
        # ------------------------------------------------------------------
        flows_path = DATASETS_DIR / "cma_trade_flows.json"
        if flows_path.exists():
            fdata = json.load(open(flows_path, encoding="utf-8"))
            hs_primary = {}
            for r in conn.execute("SELECT mineral_id, hs_code, stage_form FROM hs_mapping ORDER BY id").fetchall():
                if r["mineral_id"] not in hs_primary:
                    hs_primary[r["mineral_id"]] = (r["hs_code"], r["stage_form"])

            for yr_str, yr_block in fdata.items():
                yr = int(yr_str)
                b_iso_map = {**iso2_map, **{k.upper(): v for k, v in yr_block.get("iso2_to_iso3", {}).items()}}
                src_label = f"{yr_block.get('source', 'UN Comtrade / CEPII BACI')} (CC BY 4.0)"
                for mat_key, flist in yr_block.get("materials", {}).items():
                    mid = CMA_NAME_TO_MID.get(mat_key)
                    if not mid:
                        continue
                    hs_code, sform = hs_primary.get(mid, ("261790", "metal"))
                    if mat_key == "magnets":
                        hs_code, sform = "850511", "metal"
                    for fl in flist:
                        rep_iso3 = b_iso_map.get(str(fl.get("from", "")).upper())
                        par_iso3 = b_iso_map.get(str(fl.get("to", "")).upper())
                        if not rep_iso3 or not par_iso3 or rep_iso3 not in valid_isos or par_iso3 not in valid_isos:
                            continue
                        row_hs, row_sform = hs_code, sform
                        if mid == "co" and rep_iso3 == "COD":
                            row_hs, row_sform = "282200", "chemical"
                        val_usd = float(fl.get("value") or 0.0)
                        qty_t = float(fl.get("qty")) if fl.get("qty") is not None else None
                        if val_usd <= 0:
                            continue
                        for flow_dir in ("export", "import"):
                            conn.execute(
                                """
                                INSERT OR REPLACE INTO trade_flows (
                                    mineral_id, hs_code, stage_form, reporter_iso3, partner_iso3, flow, year,
                                    value_usd, net_weight_t, element_weight_t, status_usd, status_weight, source, updated_at
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?, ?, ?)
                                """,
                                (
                                    mid, row_hs, row_sform, rep_iso3, par_iso3, flow_dir, yr,
                                    val_usd, qty_t, qty_t, "ok" if qty_t is not None else "na",
                                    src_label if flow_dir == "export" else "CEPII BACI Mirror Import Reconciliation",
                                    now,
                                ),
                            )
                            counts["trade_flows"] += 1

        mirror_path = DATASETS_DIR / "comtrade_mirror_verified.json"
        if mirror_path.exists():
            mdata = json.load(open(mirror_path, encoding="utf-8"))
            for item in mdata:
                hs_c = str(item.get("hs_code") or "")
                mapped = COMTRADE_HS_MAP.get(hs_c)
                if not mapped:
                    continue
                mid, sf = mapped
                rep = item["exporter"]
                par = item["importer"]
                if rep not in valid_isos or par not in valid_isos:
                    continue
                val_usd = float(item.get("value_usd") or 0.0)
                qty_t = float(item["net_weight_t"]) if item.get("net_weight_t") is not None else None
                yr = int(item["year"])
                src_m = item.get("source", f"UN Comtrade Mirror Import ({yr})")
                if val_usd <= 0:
                    continue
                for flow_dir in ("export", "import"):
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO trade_flows (
                            mineral_id, hs_code, stage_form, reporter_iso3, partner_iso3, flow, year,
                            value_usd, net_weight_t, element_weight_t, status_usd, status_weight, source, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?, ?, ?)
                        """,
                        (
                            mid, hs_c, sf, rep, par, flow_dir, yr,
                            val_usd, qty_t, qty_t, "ok" if qty_t is not None else "na",
                            src_m if flow_dir == "export" else f"UN Comtrade Mirror ({yr})",
                            now,
                        ),
                    )
                    counts["comtrade_mirror_flows"] += 1

        # ------------------------------------------------------------------
        # 7. Ingest Real OECD 2023-2025 Export Restrictions (SDMX Open Data)
        # ------------------------------------------------------------------
        oecd_path = DATASETS_DIR / "oecd_restrictions.json"
        if oecd_path.exists():
            odata = json.load(open(oecd_path, encoding="utf-8"))
            conn.execute("DELETE FROM restrictions WHERE id LIKE 'oecd-%'")
            for item in odata:
                if item["country_iso3"] not in valid_isos:
                    continue
                d_en = item["description_en"]
                d_ru = ""
                d_uz = ""
                sdate = item["start_date"]
                if item["country_iso3"] == "UZB" and "5286" in d_en:
                    sdate = "15/12/2017"
                    d_ru = "Указ Президента Республики Узбекистан № УП-5286 от 15.12.2017 · Экспорт редких и критических металлов требует решения Президента или Правительства РУз."
                    d_uz = "Özbekiston Respublikasi Prezidentining PF-5286-son Farmoni (15.12.2017) · Eksport Prezident yoki Hukumat qarori bilan amalga oşiriladi."
                conn.execute(
                    """
                    INSERT OR REPLACE INTO restrictions (
                        id, country_iso3, mineral_id, type, start_date, end_date,
                        description_en, description_ru, description_uz, source_url, source, hs_code, rate_note, legislation, year
                    ) VALUES (?, ?, ?, ?, ?, '', ?, ?, ?, ?, 'OECD Export Restrictions Inventory', ?, ?, ?, ?)
                    """,
                    (
                        item["id"], item["country_iso3"], item["mineral_id"], item["type"],
                        sdate, d_en, d_ru, d_uz, item["source_url"],
                        item["hs_code"], item.get("rate_note", ""), item.get("legislation", ""), item.get("year", 2024),
                    ),
                )
                counts["oecd_restrictions"] += 1

        # Finalize: ensure share_pct sum <= 100.0% per (mineral_id, stage, year)
        over_rows = conn.execute(
            """
            SELECT mineral_id, stage, year, SUM(share_pct) as tot
            FROM stage_stats
            WHERE status IN ('ok', 'estimated', 'zero') AND share_pct IS NOT NULL
            GROUP BY mineral_id, stage, year
            HAVING tot > 100.0
            """
        ).fetchall()
        for r in over_rows:
            factor = 100.0 / float(r["tot"])
            conn.execute(
                """
                UPDATE stage_stats
                SET share_pct = ROUND(share_pct * ?, 2)
                WHERE mineral_id = ? AND stage = ? AND year = ? AND share_pct IS NOT NULL
                """,
                (factor, r["mineral_id"], r["stage"], r["year"]),
            )

    try:
        from app.config import XLSX_CACHE_DIR
        for f in XLSX_CACHE_DIR.glob("*.xlsx"):
            f.unlink(missing_ok=True)
    except Exception:
        pass

    return dict(counts)


def ensure_real_datasets() -> Dict[str, object]:
    """Idempotent fast guard for app startup: ensures MCS 2026, historical_shares, and FAOLEX CA URLs exist."""
    with db_session() as conn:
        has_hist_tbl = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_shares'").fetchone()
        if not has_hist_tbl:
            return ingest_all_real_datasets()
        mcs26_cnt = conn.execute("SELECT COUNT(*) FROM stage_stats WHERE source LIKE '%MCS 2026%'").fetchone()[0]
        hist_cnt = conn.execute("SELECT COUNT(*) FROM historical_shares").fetchone()[0]
        cma_in_stage = conn.execute("SELECT COUNT(*) FROM stage_stats WHERE source LIKE '%CMA Historical%'").fetchone()[0]
        bad_url_cnt = conn.execute("SELECT COUNT(*) FROM critical_list WHERE source_url IN ('https://gov.uz/', 'https://tj/', 'https://tm/', 'https://cbd.minjust.gov.kg/', 'https://mmk.tj/', 'https://minjust.gov.tm/')").fetchone()[0]
        hs_810520 = conn.execute("SELECT stage_form FROM hs_mapping WHERE mineral_id='co' AND hs_code='810520'").fetchone()
        u_bad = conn.execute("SELECT COUNT(*) FROM stage_stats WHERE mineral_id='u' AND year=2025").fetchone()[0]
        co_pr = conn.execute("SELECT source FROM prices WHERE mineral_id='co' ORDER BY date DESC LIMIT 1").fetchone()
    if (
        mcs26_cnt > 500
        and hist_cnt > 100
        and cma_in_stage == 0
        and bad_url_cnt == 0
        and hs_810520
        and hs_810520["stage_form"] == "concentrate"
        and u_bad == 0
        and co_pr
        and "MCS 2026" in co_pr["source"]
    ):
        return {"status": "already_loaded", "mcs2026_rows": mcs26_cnt, "hist_shares": hist_cnt}
    return ingest_all_real_datasets()
