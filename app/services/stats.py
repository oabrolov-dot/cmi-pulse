"""
Сервис аналитики: перечни КВМ, 4 этапа цепочки поставок, профили минералов и стран, сравнение двух стран.
"""
import json
from typing import Any, Dict, List, Optional
from app.db import db_session
from app.i18n import db_lang, tr_text

STAGES = ("reserves", "resources", "mining", "processing")
NON_ISO_TERRITORIES = {"ATA", "ATF", "CYN", "KOS", "ESH", "SOL"}


def get_allowed_mineral_ids(conn, lists: str = "", mode: str = "any") -> Optional[set]:
    if not lists:
        return None
    issuers = [x.strip().lower() for x in lists.split(",") if x.strip() in ("us", "eu", "iea", "ca")]
    if not issuers:
        return None
    sets = []
    for iss in issuers:
        rows = conn.execute(
            """
            SELECT DISTINCT cli.mineral_id FROM critical_list_item cli
            JOIN critical_list cl ON cl.id = cli.list_id
            WHERE cl.issuer = ?
            """,
            (iss,),
        ).fetchall()
        sets.append({r["mineral_id"] for r in rows})
    if not sets:
        return None
    if mode == "all":
        res = sets[0]
        for s in sets[1:]:
            res = res & s
        return res
    res = set()
    for s in sets:
        res |= s
    return res


def get_mineral_badges(conn, mineral_id: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT cl.issuer, cl.country_iso3, cl.version_year, cli.category
        FROM critical_list_item cli
        JOIN critical_list cl ON cl.id = cli.list_id
        WHERE cli.mineral_id = ?
        ORDER BY cl.issuer, cl.version_year DESC
        """,
        (mineral_id,),
    ).fetchall()
    badges = []
    seen = set()
    for r in rows:
        if r["issuer"] == "us":
            label = f"US {r['version_year']}"
        elif r["issuer"] == "eu":
            label = "EU SRM" if r["category"] == "strategic" else "EU CRM"
        elif r["issuer"] == "iea":
            label = f"IEA {r['version_year']}"
        else:
            label = f"CA {r['country_iso3']}"
        if label not in seen:
            seen.add(label)
            badges.append({"issuer": r["issuer"], "label": label, "category": r["category"]})
    return badges


def list_minerals(lang: str = "ru", lists: str = "", mode: str = "any", stage: str = "mining") -> List[Dict[str, Any]]:
    dl = db_lang(lang)
    name_col = f"name_{dl}"
    with db_session() as conn:
        allowed = get_allowed_mineral_ids(conn, lists, mode)
        rows = conn.execute("SELECT * FROM minerals ORDER BY id").fetchall()
        out = []

        def _top_for_stage(mid: str, st_name: str):
            if st_name == "trade":
                tr_rows = conn.execute(
                    """
                    SELECT t.reporter_iso3 AS country_iso3, SUM(COALESCE(t.value_usd, 0)) AS v,
                           c.name_en, c.name_ru, c.name_uz
                    FROM trade_flows t
                    JOIN countries c ON c.iso3 = t.reporter_iso3
                    WHERE t.mineral_id = ? AND t.flow = 'export'
                      AND t.year = (SELECT MAX(t2.year) FROM trade_flows t2 WHERE t2.mineral_id = t.mineral_id)
                    GROUP BY t.reporter_iso3
                    ORDER BY v DESC
                    """,
                    (mid,),
                ).fetchall()
                tot = sum(x["v"] for x in tr_rows)
                if tr_rows and tot > 0:
                    return {
                        "country_iso3": tr_rows[0]["country_iso3"],
                        "share_pct": round((tr_rows[0]["v"] / tot) * 100.0, 1),
                        name_col: tr_rows[0][name_col],
                        "stage": "trade",
                    }
                return None
            row = conn.execute(
                """
                SELECT s.country_iso3, s.share_pct, c.name_en, c.name_ru, c.name_uz
                FROM stage_stats s
                JOIN countries c ON c.iso3 = s.country_iso3
                WHERE s.mineral_id = ? AND s.stage = ?
                  AND s.share_pct IS NOT NULL AND s.share_pct > 0
                  AND s.status IN ('ok', 'estimated', 'zero')
                ORDER BY s.year DESC, s.share_pct DESC LIMIT 1
                """,
                (mid, st_name),
            ).fetchone()
            if row:
                return {**dict(row), "stage": st_name}
            return None

        for r in rows:
            if allowed is not None and r["id"] not in allowed:
                continue
            req_stage = stage if stage in ("reserves", "resources", "mining", "processing", "trade") else "mining"
            top = _top_for_stage(r["id"], req_stage)
            if not top:
                for fb in ("mining", "processing", "reserves", "resources", "trade"):
                    if fb == req_stage:
                        continue
                    top = _top_for_stage(r["id"], fb)
                    if top:
                        break
            out.append({
                "id": r["id"],
                "slug": r["slug"],
                "symbol": r["symbol"],
                "name": tr_text(r[name_col], lang),
                "name_en": r["name_en"],
                "category": r["category"],
                "base_unit": r["base_unit"],
                "alt_unit": r["alt_unit"],
                "is_popular": bool(top),
                "badges": get_mineral_badges(conn, r["id"]),
                "top_country": {
                    "iso3": top["country_iso3"],
                    "name": tr_text(top[name_col], lang),
                    "share_pct": top["share_pct"],
                    "stage": top["stage"],
                } if top else None,
            })
        out.sort(key=lambda x: (not x["is_popular"], x["name"]))
        return out


def _sort_withheld_bottom(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Раздел 6 ТЗ: строки Withheld и NA стоят внизу списка, не в середине."""
    normal = [r for r in rows if r["status"] not in ("withheld", "na")]
    hidden = [r for r in rows if r["status"] in ("withheld", "na")]
    normal.sort(key=lambda x: (x["share_pct"] or 0, x["value"] or 0), reverse=True)
    return normal + hidden


def get_choropleth_stats(mineral_id: str, stage: str = "mining", year: Optional[int] = None, lang: str = "ru") -> Dict[str, Any]:
    dl = db_lang(lang)
    name_col = f"name_{dl}"
    with db_session() as conn:
        if stage == "trade":
            yr = year or 2024
            rows = conn.execute(
                """
                SELECT t.reporter_iso3 AS country_iso3, c.name_en, c.name_ru, c.name_uz,
                       SUM(COALESCE(t.value_usd, 0)) AS value_usd,
                       SUM(COALESCE(t.element_weight_t, t.net_weight_t, 0)) AS weight_t,
                       MAX(t.updated_at) AS updated_at
                FROM trade_flows t
                JOIN countries c ON c.iso3 = t.reporter_iso3
                WHERE t.mineral_id = ? AND t.year = ? AND t.flow = 'export'
                GROUP BY t.reporter_iso3
                """,
                (mineral_id, yr),
            ).fetchall()
            total_usd = sum(r["value_usd"] for r in rows) or 1.0
            items = []
            for r in rows:
                items.append({
                    "country_iso3": r["country_iso3"],
                    "country_name": tr_text(r[name_col], lang),
                    "value": round(r["value_usd"], 2),
                    "weight_t": round(r["weight_t"], 2),
                    "unit": "USD",
                    "share_pct": round((r["value_usd"] / total_usd) * 100, 2),
                    "status": "ok",
                    "source": "UN Comtrade",
                    "year": yr,
                    "updated_at": r["updated_at"],
                })
            items.sort(key=lambda x: x["value"], reverse=True)
            return {"mineral_id": mineral_id, "stage": "trade", "year": yr, "unit": "USD", "source": "UN Comtrade", "withheld_top3_warning": False, "items": items}

        if not year:
            yr_row = conn.execute(
                "SELECT MAX(year) AS y FROM stage_stats WHERE mineral_id = ? AND stage = ?",
                (mineral_id, stage),
            ).fetchone()
            year = yr_row["y"] if yr_row and yr_row["y"] else 2025
        else:
            # Если точный год отсутствует в базе, берём ближайший доступный не старше запрошенного
            yr_row = conn.execute(
                "SELECT MAX(year) AS y FROM stage_stats WHERE mineral_id = ? AND stage = ? AND year <= ?",
                (mineral_id, stage, year),
            ).fetchone()
            if yr_row and yr_row["y"]:
                year = yr_row["y"]

        rows = conn.execute(
            """
            SELECT s.*, c.name_en, c.name_ru, c.name_uz
            FROM stage_stats s
            JOIN countries c ON c.iso3 = s.country_iso3
            WHERE s.mineral_id = ? AND s.stage = ? AND s.year = ?
            """,
            (mineral_id, stage, year),
        ).fetchall()

        items = []
        has_withheld = False
        for r in rows:
            if r["status"] == "withheld":
                has_withheld = True
            items.append({
                "country_iso3": r["country_iso3"],
                "country_name": tr_text(r[name_col], lang),
                "value": r["value"],
                "unit": r["unit"],
                "share_pct": r["share_pct"],
                "yoy_pct": r["yoy_pct"],
                "status": r["status"],
                "threshold_value": r["threshold_value"],
                "original_value": r["original_value"],
                "original_unit": r["original_unit"],
                "source": r["source"],
                "source_year": r["source_year"],
                "year": r["year"],
                "world_total": r["world_total"],
                "updated_at": r["updated_at"],
            })

        items = _sort_withheld_bottom(items)
        # Проверка: если Withheld у крупной страны (например США, Китай, Австралия, ДРК)
        top_producers = {"USA", "CHN", "AUS", "COD", "CHL", "IDN", "RUS", "ZAF"}
        withheld_top3 = any(i["status"] == "withheld" and i["country_iso3"] in top_producers for i in items)
        src = items[0]["source"] if items else ("WNA / OECD-NEA" if mineral_id == "u" else "")
        unit = items[0]["unit"] if items else ""
        return {
            "mineral_id": mineral_id,
            "stage": stage,
            "year": year,
            "unit": unit,
            "source": src,
            "withheld_top3_warning": withheld_top3,
            "has_withheld": has_withheld,
            "items": items,
        }


def get_mineral_profile(slug: str, lang: str = "ru", year: Optional[int] = None) -> Optional[Dict[str, Any]]:
    dl = db_lang(lang)
    name_col = f"name_{dl}"
    with db_session() as conn:
        m = conn.execute("SELECT * FROM minerals WHERE slug = ? OR id = ?", (slug, slug)).fetchone()
        if not m:
            return None
        mid = m["id"]
        stages = {}
        for st in ("reserves", "resources", "mining", "processing"):
            stages[st] = get_choropleth_stats(mid, st, year, lang)
        avail_years = [
            r["year"] for r in conn.execute(
                "SELECT DISTINCT year FROM stage_stats WHERE mineral_id = ? ORDER BY year DESC",
                (mid,),
            ).fetchall()
        ]

        # BUG-01 & BUG-03: Торговля фильтруется по году и без дублей
        avail_trade_years = [
            r["year"] for r in conn.execute(
                "SELECT DISTINCT year FROM trade_flows WHERE mineral_id = ? ORDER BY year DESC",
                (mid,),
            ).fetchall()
        ]
        trade_year = year if year is not None else (avail_trade_years[0] if avail_trade_years else None)
        trade_rows = []
        if trade_year is not None:
            trade_rows = conn.execute(
                """
                SELECT t.*, c1.name_en AS rep_en, c1.name_ru AS rep_ru, c1.name_uz AS rep_uz,
                       c2.name_en AS par_en, c2.name_ru AS par_ru, c2.name_uz AS par_uz
                FROM trade_flows t
                JOIN countries c1 ON c1.iso3 = t.reporter_iso3
                JOIN countries c2 ON c2.iso3 = t.partner_iso3
                WHERE t.mineral_id = ? AND t.year = ?
                ORDER BY t.value_usd DESC
                """,
                (mid, trade_year),
            ).fetchall()

        price_unit_map_ru = {
            "dollars per metric ton": "долл./т",
            "dollars per pound": "долл./фунт",
            "cents per pound": "центов/фунт",
            "dollars per kilogram": "долл./кг",
            "dollars per gram": "долл./г",
            "dollars per troy ounce": "долл./тр. унц.",
            "dollars per ton": "долл./короткая т",
            "dollars per dry metric ton unit": "долл./м.т.е.",
        }
        price_unit_map_uz = {
            "dollars per metric ton": "USD/t",
            "dollars per pound": "USD/funt",
            "cents per pound": "sent/funt",
            "dollars per kilogram": "USD/kg",
            "dollars per gram": "USD/g",
            "dollars per troy ounce": "USD/tr. unsiya",
            "dollars per ton": "USD/qisqa t",
            "dollars per dry metric ton unit": "USD/d.m.t.u.",
        }
        prices = []
        for r in conn.execute("SELECT * FROM prices WHERE mineral_id = ? ORDER BY date", (mid,)).fetchall():
            pd = dict(r)
            pu = pd.get("unit") or ""
            if dl == "ru":
                pd["unit"] = price_unit_map_ru.get(pu, pu.replace("USD/t", "долл./т"))
            elif dl == "uz":
                pd["unit"] = price_unit_map_uz.get(pu, pu)
            prices.append(pd)
        restr_rows = conn.execute(
            """
            SELECT r.*, c.name_en AS c_en, c.name_ru AS c_ru, c.name_uz AS c_uz
            FROM restrictions r
            LEFT JOIN countries c ON c.iso3 = r.country_iso3
            WHERE r.mineral_id = ?
            ORDER BY r.year DESC, r.country_iso3, r.hs_code
            """,
            (mid,),
        ).fetchall()
        restrictions = [
            {
                **dict(r),
                "country_name": tr_text(r[f"c_{dl}"], lang) if r[f"c_{dl}"] else r["country_iso3"],
            }
            for r in restr_rows
        ]
        restricted_isos = {r["country_iso3"] for r in restrictions if r.get("country_iso3")}
        restricted_supply_pct = round(
            min(
                100.0,
                sum(
                    float(it["share_pct"])
                    for it in stages["mining"]["items"]
                    if it.get("country_iso3") in restricted_isos and it.get("share_pct") is not None
                ),
            ),
            1,
        )

        hs_codes = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM hs_mapping WHERE mineral_id = ? ORDER BY tier, hs_code",
                (mid,),
            ).fetchall()
        ]

        ana_row = conn.execute(
            """
            SELECT a.*, c.name_en AS eu_en, c.name_ru AS eu_ru, c.name_uz AS eu_uz
            FROM mineral_analytics a
            LEFT JOIN countries c ON c.iso3 = a.eu_crma_top_iso3
            WHERE a.mineral_id = ?
            """,
            (mid,),
        ).fetchone()
        analytics: Optional[Dict[str, Any]] = None
        if ana_row:
            eu_top_name = tr_text(ana_row[f"eu_{dl}"], lang) if ana_row[f"eu_{dl}"] else ana_row["eu_crma_top_iso3"]
            analytics = {
                "eol_rir_pct": ana_row["eol_rir_pct"],
                "companionality_pct": ana_row["companionality_pct"],
                "substitutability": ana_row["substitutability"],
                "dissipation_note": ana_row["dissipation_note"],
                "eu_crma_stage": ana_row["eu_crma_stage"],
                "eu_crma_top_iso3": ana_row["eu_crma_top_iso3"],
                "eu_crma_top_name": eu_top_name,
                "eu_crma_max_share_pct": ana_row["eu_crma_max_share_pct"],
                "eu_crma_over_65": bool(ana_row["eu_crma_max_share_pct"] is not None and float(ana_row["eu_crma_max_share_pct"]) >= 65.0),
                "clean_energy_pct": ana_row["clean_energy_pct"],
                "demand_growth_2040": ana_row["demand_growth_2040"],
                "demand_outlook": ana_row["demand_outlook"],
                "end_uses": json.loads(ana_row["end_uses_json"] or "[]"),
                "iea_scenarios": json.loads(ana_row["iea_scenarios_json"] or "{}"),
                "us_feoc_exposed": bool(ana_row["us_feoc_exposed"]),
                "sources": json.loads(ana_row["sources_json"] or "[]"),
            }

        deposits = [dict(r) for r in conn.execute("SELECT * FROM deposits WHERE minerals_json LIKE ?", (f'%"{mid}"%',)).fetchall()]
        facilities = [dict(r) for r in conn.execute("SELECT * FROM facilities WHERE minerals_json LIKE ?", (f'%"{mid}"%',)).fetchall()]

        flows_export = [r for r in trade_rows if r["flow"] == "export"]
        flows_import = [r for r in trade_rows if r["flow"] == "import"]

        # BUG-15: Полнота веса в торговле (None при 0 записей), считаем только по export во избежание 2x дублей
        total_t = len(flows_export)
        with_weight = sum(1 for r in flows_export if r["net_weight_t"] is not None)
        weight_completeness = round((with_weight / total_t) * 100) if total_t else None

        # DATA-06: Индекс концентрации (HHI, шкала 0–10 000 по порогам DOJ/FTC 2023)
        def _calc_hhi(st_dict):
            st_items = st_dict["items"]
            shares = [float(x["share_pct"]) for x in st_items if x.get("share_pct") is not None and x["status"] in ("ok", "estimated", "zero")]
            if not shares:
                return None
            hhi_10k = round(min(10000.0, sum(s * s for s in shares)))
            score = round(hhi_10k / 100.0, 1)
            level = "critical" if hhi_10k >= 5000 else ("high" if hhi_10k > 1800 else ("moderate" if hhi_10k >= 1000 else "low"))
            return {
                "score": score,
                "score_10k": hhi_10k,
                "level": level,
                "year": st_dict.get("year"),
                "has_withheld": bool(st_dict.get("has_withheld")),
            }

        hhi_mining = _calc_hhi(stages["mining"])
        hhi_processing = _calc_hhi(stages["processing"])

        # BUG-02: Симулятор зависимости покупателей (агрегация строго по export во избежание дублей с mirror import)
        partner_totals: Dict[str, float] = {}
        pair_totals: Dict[tuple, Dict[str, Any]] = {}
        exp_totals: Dict[str, Dict[str, Any]] = {}
        imp_totals: Dict[str, Dict[str, Any]] = {}
        for r in flows_export:
            val = float(r["value_usd"] or 0.0)
            rep_iso = r["reporter_iso3"]
            par_iso = r["partner_iso3"]
            rep_nm = tr_text(r[f"rep_{dl}"], lang)
            par_nm = tr_text(r[f"par_{dl}"], lang)
            partner_totals[par_iso] = partner_totals.get(par_iso, 0.0) + val
            exp_e = exp_totals.setdefault(rep_iso, {"iso3": rep_iso, "name": rep_nm, "total": 0.0})
            exp_e["total"] += val
            imp_e = imp_totals.setdefault(par_iso, {"iso3": par_iso, "name": par_nm, "total": 0.0})
            imp_e["total"] += val
            pkey = (rep_iso, par_iso)
            if pkey not in pair_totals:
                pair_totals[pkey] = {
                    "exporter_iso3": rep_iso,
                    "exporter_name": rep_nm,
                    "importer_iso3": par_iso,
                    "importer_name": par_nm,
                    "value_usd": 0.0,
                    "hs_codes": set(),
                }
            pair_totals[pkey]["value_usd"] += val
            pair_totals[pkey]["hs_codes"].add(r["hs_code"])

        top_exporters = sorted(exp_totals.values(), key=lambda x: x["total"], reverse=True)[:6]
        top_importers = sorted(imp_totals.values(), key=lambda x: x["total"], reverse=True)[:6]
        matrix_cells = []
        max_cell_val = 0.0
        for ri, ex in enumerate(top_exporters):
            for ci, im in enumerate(top_importers):
                pk = (ex["iso3"], im["iso3"])
                v = round(pair_totals[pk]["value_usd"], 0) if pk in pair_totals else 0.0
                if v > max_cell_val:
                    max_cell_val = v
                matrix_cells.append([ci, ri, v])
        trade_matrix = {
            "exporters": top_exporters,
            "importers": top_importers,
            "cells": matrix_cells,
            "max_val": max_cell_val,
        }

        buyer_dependencies = []
        for p in pair_totals.values():
            ptot = partner_totals.get(p["importer_iso3"], 0.0)
            if ptot > 0:
                dep_pct = round((p["value_usd"] / ptot) * 100.0, 1)
                buyer_dependencies.append({
                    "exporter_iso3": p["exporter_iso3"],
                    "exporter_name": p["exporter_name"],
                    "importer_iso3": p["importer_iso3"],
                    "importer_name": p["importer_name"],
                    "value_usd": p["value_usd"],
                    "dependency_pct": dep_pct,
                    "year": trade_year,
                    "hs_codes": sorted(p["hs_codes"]),
                    "unit": "USD",
                })
        buyer_dependencies.sort(key=lambda x: x["dependency_pct"], reverse=True)

        # Историческая динамика по годам (2015-2025): доля % (historical_shares + stage_stats) и объём (stage_stats)
        hist_rows = conn.execute(
            """
            SELECT s.year, s.country_iso3, s.share_pct, s.value, c.name_en, c.name_ru, c.name_uz
            FROM stage_stats s
            JOIN countries c ON c.iso3 = s.country_iso3
            WHERE s.mineral_id = ? AND s.stage = 'mining' AND s.share_pct IS NOT NULL
            ORDER BY s.year ASC, s.share_pct DESC
            """,
            (mid,),
        ).fetchall()
        seen_hist = {(r["year"], r["country_iso3"]) for r in hist_rows}
        history = [
            {
                "year": r["year"],
                "iso3": r["country_iso3"],
                "country_name": tr_text(r[name_col], lang),
                "share_pct": r["share_pct"],
                "value": r["value"],
            }
            for r in hist_rows
        ]
        cma_h = conn.execute(
            """
            SELECT h.year, h.country_iso3, h.share_pct, c.name_en, c.name_ru, c.name_uz
            FROM historical_shares h
            JOIN countries c ON c.iso3 = h.country_iso3
            WHERE h.mineral_id = ? AND h.stage = 'mining'
            ORDER BY h.year ASC, h.share_pct DESC
            """,
            (mid,),
        ).fetchall()
        for r in cma_h:
            if (r["year"], r["country_iso3"]) not in seen_hist:
                history.append({
                    "year": r["year"],
                    "iso3": r["country_iso3"],
                    "country_name": tr_text(r[name_col], lang),
                    "share_pct": r["share_pct"],
                    "value": None,
                })
        history.sort(key=lambda x: (x["year"], -(x["share_pct"] or 0.0)))

        # FEAT-08: Composite Supply Risk Index (0-100)
        hhi_m = hhi_mining["score"] if hhi_mining else 0.0
        hhi_p = hhi_processing["score"] if hhi_processing else hhi_m
        restr_bonus = min(15.0, len(restrictions) * 5.0)
        sub_bonus = {"ree": 15.0, "pgm": 12.0, "tech": 10.0, "battery": 8.0, "base": 4.0, "alloy": 3.0}.get(m["category"], 5.0)
        comp_score = round(min(100.0, (0.40 * hhi_m) + (0.45 * hhi_p) + restr_bonus + sub_bonus), 1)
        comp_level = "critical" if comp_score >= 60 else ("high" if comp_score >= 35 else ("moderate" if comp_score >= 18 else "low"))
        composite_risk = {
            "score": comp_score,
            "level": comp_level,
            "restrictions_count": len(restrictions),
            "hhi_mining": hhi_m,
            "hhi_processing": hhi_p,
        }

        return {
            "mineral": {
                "id": mid,
                "slug": m["slug"],
                "symbol": m["symbol"],
                "name": tr_text(m[name_col], lang),
                "category": m["category"],
                "base_unit": m["base_unit"],
                "alt_unit": m["alt_unit"],
                "uses": tr_text(m[f"uses_{dl}"], lang),
                "description": tr_text(m[f"description_{dl}"], lang),
                "risk_note": tr_text(m[f"risk_note_{dl}"], lang),
                "badges": get_mineral_badges(conn, mid),
                "hhi_mining": hhi_mining,
                "hhi_processing": hhi_processing,
                "composite_risk": composite_risk,
            },
            "stages": stages,
            "available_years": avail_years,
            "all_years": list(range(2025, 2014, -1)),
            "selected_year": year,
            "history": history,
            "buyer_dependencies": buyer_dependencies,
            "trade": {
                "flows": [
                    {
                        **dict(r),
                        "reporter_name": tr_text(r[f"rep_{dl}"], lang),
                        "partner_name": tr_text(r[f"par_{dl}"], lang),
                    }
                    for r in flows_export
                ],
                "flows_import": [
                    {
                        **dict(r),
                        "reporter_name": tr_text(r[f"rep_{dl}"], lang),
                        "partner_name": tr_text(r[f"par_{dl}"], lang),
                    }
                    for r in flows_import
                ],
                "matrix": trade_matrix,
                "weight_completeness_pct": weight_completeness,
                "trade_year": trade_year,
                "available_years": avail_trade_years,
            },
            "prices": prices,
            "restrictions": restrictions,
            "restricted_supply_pct": restricted_supply_pct,
            "hs_codes": hs_codes,
            "analytics": analytics,
            "deposits": deposits,
            "facilities": facilities,
        }


def get_country_profile(iso3: str, lang: str = "ru", lists: str = "", mode: str = "any", year: Optional[int] = None) -> Optional[Dict[str, Any]]:
    dl = db_lang(lang)
    name_col = f"name_{dl}"
    with db_session() as conn:
        c = conn.execute("SELECT * FROM countries WHERE iso3 = ?", (iso3.upper(),)).fetchone()
        if not c:
            return None
        allowed = get_allowed_mineral_ids(conn, lists, mode)
        avail_years = [
            r["year"] for r in conn.execute(
                "SELECT DISTINCT year FROM stage_stats WHERE country_iso3 = ? ORDER BY year DESC",
                (c["iso3"],),
            ).fetchall()
        ]
        sql_stats = """
            SELECT s.*, m.slug, m.symbol, m.name_en, m.name_ru, m.name_uz, m.category
            FROM stage_stats s
            JOIN minerals m ON m.id = s.mineral_id
            WHERE s.country_iso3 = ?
        """
        params_st: list = [c["iso3"]]
        if year:
            sql_stats += " AND s.year <= ?"
            params_st.append(year)
        sql_stats += " ORDER BY s.year DESC, s.share_pct DESC"
        rows = conn.execute(sql_stats, params_st).fetchall()

        # Берём последний доступный год для каждой пары (mineral_id, stage)
        latest: Dict[tuple, Dict[str, Any]] = {}
        for r in rows:
            if allowed is not None and r["mineral_id"] not in allowed:
                continue
            key = (r["mineral_id"], r["stage"])
            if key not in latest:
                latest[key] = {
                    **dict(r),
                    "mineral_name": tr_text(r[name_col], lang),
                }

        trade_rows = conn.execute(
            """
            SELECT t.*, m.symbol, m.name_en, m.name_ru, m.name_uz,
                   c1.name_en AS rep_en, c1.name_ru AS rep_ru, c1.name_uz AS rep_uz,
                   c2.name_en AS par_en, c2.name_ru AS par_ru, c2.name_uz AS par_uz
            FROM trade_flows t
            JOIN minerals m ON m.id = t.mineral_id
            JOIN countries c1 ON c1.iso3 = t.reporter_iso3
            JOIN countries c2 ON c2.iso3 = t.partner_iso3
            WHERE (t.reporter_iso3 = ? OR t.partner_iso3 = ?) AND t.flow = 'export'
            ORDER BY t.value_usd DESC
            """,
            (c["iso3"], c["iso3"]),
        ).fetchall()

        deposits = [dict(r) for r in conn.execute("SELECT * FROM deposits WHERE country_iso3 = ?", (c["iso3"],)).fetchall()]
        facilities = [dict(r) for r in conn.execute("SELECT * FROM facilities WHERE country_iso3 = ?", (c["iso3"],)).fetchall()]
        restrictions_raw = [dict(r) for r in conn.execute("SELECT * FROM restrictions WHERE country_iso3 = ?", (c["iso3"],)).fetchall()]
        seen_restr = {}
        restrictions = []
        for rr in restrictions_raw:
            rkey = (rr.get("type"), rr.get("hs_code") or "", rr.get("legislation") or rr.get("description_en"))
            if rkey not in seen_restr:
                seen_restr[rkey] = rr
                restrictions.append(rr)

        unit_localized_facilities = []
        for f in facilities:
            fc = dict(f)
            u = fc.get("unit") or ""
            if dl == "ru":
                u = u.replace("/yr", "/год").replace("t ", "т ")
            elif dl == "uz":
                u = u.replace("/yr", "/yil")
            fc["unit"] = u
            unit_localized_facilities.append(fc)

        for d in deposits:
            u = d.get("unit") or ""
            if dl == "ru":
                u = u.replace("/yr", "/год").replace("t ", "т ")
            elif dl == "uz":
                u = u.replace("/yr", "/yil")
            d["unit"] = u

        reg_labels = {
            "en": {"Central Asia": "Central Asia", "EU": "EU", "North America": "North America", "South America": "South America", "Asia": "Asia", "Europe": "Europe", "Africa": "Africa", "Sub-Saharan Africa": "Sub-Saharan Africa", "North Africa": "North Africa", "Eurasia": "Eurasia", "Middle East": "Middle East", "Oceania": "Oceania"},
            "ru": {"Central Asia": "Центральная Азия", "EU": "ЕС", "North America": "Северная Америка", "South America": "Южная Америка", "Asia": "Азия", "Europe": "Европа", "Africa": "Африка", "Sub-Saharan Africa": "Африка южнее Сахары", "North Africa": "Северная Африка", "Eurasia": "Евразия", "Middle East": "Ближний Восток", "Oceania": "Океания"},
            "uz": {"Central Asia": "Markaziy Osiyo", "EU": "YI", "North America": "Şimoliy Amerika", "South America": "Janubiy Amerika", "Asia": "Osiyo", "Europe": "Yevropa", "Africa": "Afrika", "Sub-Saharan Africa": "Sahroi Kabir janubi", "North Africa": "Şimoliy Afrika", "Eurasia": "Yevroosiyo", "Middle East": "Yaqin Şarq", "Oceania": "Okeaniya"},
        }[dl]

        # BUG-06: Потенциал переработки ("Следующий передел"): различаем 0 и NA (None)
        by_min: Dict[str, Dict[str, Any]] = {}
        for item in latest.values():
            m_entry = by_min.setdefault(item["mineral_id"], {
                "mineral_id": item["mineral_id"],
                "slug": item["slug"],
                "symbol": item["symbol"],
                "mineral_name": item["mineral_name"],
                "mining_share": None,
                "processing_share": None,
                "processing_status": "na",
            })
            if item["stage"] == "mining" and item["status"] in ("ok", "estimated", "zero") and item["share_pct"] is not None:
                m_entry["mining_share"] = float(item["share_pct"])
            elif item["stage"] == "processing" and item["status"] in ("ok", "estimated", "zero") and item["share_pct"] is not None:
                m_entry["processing_share"] = float(item["share_pct"])
                m_entry["processing_status"] = item["status"]
        next_stage_potential = [
            v for v in by_min.values()
            if v["mining_share"] is not None and v["mining_share"] >= 0.5
            and (v["processing_share"] is None or v["processing_share"] < (v["mining_share"] * 0.5))
        ]
        next_stage_potential.sort(key=lambda x: x["mining_share"], reverse=True)

        return {
            "country": {
                "iso3": c["iso3"],
                "iso2": c["iso2"],
                "name": tr_text(c[name_col], lang),
                "region": c["region"],
                "region_label": tr_text(reg_labels.get(c["region"], c["region"]), lang),
                "is_ca": bool(c["is_ca"]),
                "lat": c["lat"],
                "lon": c["lon"],
            },
            "stats": list(latest.values()),
            "available_years": avail_years,
            "selected_year": year,
            "next_stage_potential": next_stage_potential,
            "trade": [
                {
                    **dict(r),
                    "mineral_name": tr_text(r[name_col], lang),
                    "reporter_name": tr_text(r[f"rep_{dl}"], lang),
                    "partner_name": tr_text(r[f"par_{dl}"], lang),
                }
                for r in trade_rows
            ],
            "deposits": deposits,
            "facilities": unit_localized_facilities,
            "restrictions": restrictions,
        }


def compare_countries(
    iso_a: str,
    iso_b: str,
    mineral_id: Optional[str] = None,
    year: Optional[int] = None,
    lists: str = "",
    mode: str = "any",
    lang: str = "ru",
) -> Dict[str, Any]:
    """Раздел 8 ТЗ: Сравнение двух стран бок о бок по 4 этапам + торговля между A и B."""
    dl = db_lang(lang)
    name_col = f"name_{dl}"
    with db_session() as conn:
        ca = conn.execute("SELECT * FROM countries WHERE iso3 = ?", (iso_a.upper(),)).fetchone()
        cb = conn.execute("SELECT * FROM countries WHERE iso3 = ?", (iso_b.upper(),)).fetchone()
        if not ca or not cb:
            return {"error": "Country not found"}

        allowed = get_allowed_mineral_ids(conn, lists, mode)
        min_sql = "SELECT * FROM minerals"
        params: list = []
        if mineral_id and mineral_id != "all":
            min_sql += " WHERE id = ?"
            params.append(mineral_id)
        minerals = [dict(r) for r in conn.execute(min_sql, params).fetchall()]
        if allowed is not None:
            minerals = [m for m in minerals if m["id"] in allowed]

        stage_rows = []
        for m in minerals:
            mid = m["id"]
            for st in ("reserves", "mining", "processing"):
                ra = conn.execute(
                    "SELECT * FROM stage_stats WHERE mineral_id=? AND country_iso3=? AND stage=? " + ("AND year=?" if year else "ORDER BY year DESC LIMIT 1"),
                    (mid, ca["iso3"], st, year) if year else (mid, ca["iso3"], st),
                ).fetchone()
                rb = conn.execute(
                    "SELECT * FROM stage_stats WHERE mineral_id=? AND country_iso3=? AND stage=? " + ("AND year=?" if year else "ORDER BY year DESC LIMIT 1"),
                    (mid, cb["iso3"], st, year) if year else (mid, cb["iso3"], st),
                ).fetchone()
                if not ra and not rb:
                    continue

                def _fmt(r):
                    if not r:
                        return {"value": None, "share_pct": None, "status": "na", "unit": m["base_unit"], "year": year or 2025, "source": ""}
                    return {
                        "value": r["value"],
                        "share_pct": r["share_pct"],
                        "status": r["status"],
                        "unit": r["unit"],
                        "year": r["year"],
                        "source": r["source"],
                    }

                a_d = _fmt(ra)
                b_d = _fmt(rb)
                # Разница не считается, если хотя бы одна сторона withheld или na (раздел 8 ТЗ)
                diff_share = None
                if a_d["status"] in ("ok", "zero", "estimated") and b_d["status"] in ("ok", "zero", "estimated"):
                    if a_d["share_pct"] is not None and b_d["share_pct"] is not None:
                        diff_share = round(a_d["share_pct"] - b_d["share_pct"], 2)

                stage_rows.append({
                    "mineral_id": mid,
                    "mineral_symbol": m["symbol"],
                    "mineral_name": tr_text(m[name_col], lang),
                    "stage": st,
                    "a": a_d,
                    "b": b_d,
                    "diff_share_pct": diff_share,
                })

        # BUG-01 & BUG-03: Двусторонняя торговля A <-> B с фильтрацией по году и без дублей
        b_sql = """
            SELECT t.*, m.symbol, m.name_en, m.name_ru, m.name_uz,
                   c1.name_en AS rep_en, c1.name_ru AS rep_ru, c1.name_uz AS rep_uz,
                   c2.name_en AS par_en, c2.name_ru AS par_ru, c2.name_uz AS par_uz
            FROM trade_flows t
            JOIN minerals m ON m.id = t.mineral_id
            JOIN countries c1 ON c1.iso3 = t.reporter_iso3
            JOIN countries c2 ON c2.iso3 = t.partner_iso3
            WHERE ((t.reporter_iso3 = ? AND t.partner_iso3 = ?) OR (t.reporter_iso3 = ? AND t.partner_iso3 = ?))
              AND t.flow = 'export'
        """
        b_params: list = [ca["iso3"], cb["iso3"], cb["iso3"], ca["iso3"]]
        if year:
            b_sql += " AND t.year = ?"
            b_params.append(year)
        else:
            b_sql += " AND t.year = (SELECT MAX(t2.year) FROM trade_flows t2 WHERE t2.mineral_id = t.mineral_id)"
        b_sql += " ORDER BY t.value_usd DESC LIMIT 20"
        bilateral = conn.execute(b_sql, b_params).fetchall()

        return {
            "country_a": {"iso3": ca["iso3"], "name": tr_text(ca[name_col], lang), "lat": ca["lat"], "lon": ca["lon"]},
            "country_b": {"iso3": cb["iso3"], "name": tr_text(cb[name_col], lang), "lat": cb["lat"], "lon": cb["lon"]},
            "rows": stage_rows,
            "bilateral_trade": [
                {
                    **dict(r),
                    "mineral_name": tr_text(r[name_col], lang),
                    "reporter_name": tr_text(r[f"rep_{dl}"], lang),
                    "partner_name": tr_text(r[f"par_{dl}"], lang),
                }
                for r in bilateral
            ],
        }


def list_country_cards(lang: str = "ru", limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """BUG-04 & DATA-09: Returns countries with non-zero mineral_count, top5_count, and ISO status."""
    dl = db_lang(lang)
    col = f"name_{dl}"
    with db_session() as conn:
        # Compute top-5 mining mineral counts per country (latest year per mineral)
        top5_rows = conn.execute(
            """
            SELECT s.mineral_id, s.country_iso3, s.share_pct
            FROM stage_stats s
            WHERE s.stage = 'mining' AND s.status IN ('ok', 'estimated', 'zero')
              AND s.share_pct IS NOT NULL AND s.share_pct > 0
              AND s.year = (SELECT MAX(s2.year) FROM stage_stats s2 WHERE s2.mineral_id=s.mineral_id AND s2.stage='mining')
            ORDER BY s.mineral_id, s.share_pct DESC
            """
        ).fetchall()
        top5_map: Dict[str, int] = {}
        per_min_cnt: Dict[str, int] = {}
        for r in top5_rows:
            mid = r["mineral_id"]
            c = per_min_cnt.get(mid, 0)
            if c < 5:
                per_min_cnt[mid] = c + 1
                top5_map[r["country_iso3"]] = top5_map.get(r["country_iso3"], 0) + 1

        rows = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT c.iso3, c.iso2, c.{col} as name, c.region, c.is_ca,
                       COUNT(DISTINCT CASE WHEN s.status IN ('ok','estimated','zero')
                             AND (COALESCE(s.value, 0) > 0 OR COALESCE(s.share_pct, 0) > 0) THEN s.mineral_id END) as mineral_count,
                       (SELECT m.symbol FROM stage_stats s2 JOIN minerals m ON m.id=s2.mineral_id
                        WHERE s2.country_iso3=c.iso3 AND s2.share_pct IS NOT NULL AND s2.share_pct > 0
                        ORDER BY s2.share_pct DESC LIMIT 1) as top_symbol
                FROM countries c
                LEFT JOIN stage_stats s ON s.country_iso3 = c.iso3
                WHERE c.iso3 != 'ATA'
                GROUP BY c.iso3
                ORDER BY c.is_ca DESC, mineral_count DESC, c.{col}
                """
            ).fetchall()
        ]
    out = []
    for r in rows:
        r["name"] = tr_text(r["name"], lang)
        r["top5_count"] = top5_map.get(r["iso3"], 0)
        r["is_official_iso"] = r["iso3"] not in NON_ISO_TERRITORIES
        r["has_data"] = r["mineral_count"] > 0
        out.append(r)
    if limit:
        active = [x for x in out if x["is_official_iso"] and x["has_data"]]
        return active[:limit]
    return out


def get_region_profile(region_code: str, lang: str = "ru") -> Optional[Dict[str, Any]]:
    """Сводный профиль региона целиком: CA, EU, NA, SA, ASIA, EUR, AFR, OCE, ME."""
    code = region_code.upper()
    REGION_DEFS = {
        "CA": (["Central Asia"], {"en": "Central Asia (5 Countries)", "ru": "Центральная Азия (5 стран)", "uz": "Markaziy Osiyo (5 mamlakat)"}),
        "EU": (["EU"], {"en": "European Union (27 Countries)", "ru": "Европейский Союз (27 стран)", "uz": "Yevropa Ittifoqi (27 mamlakat)"}),
        "NA": (["North America"], {"en": "North America", "ru": "Северная Америка", "uz": "Şimoliy Amerika"}),
        "SA": (["South America"], {"en": "South America", "ru": "Южная Америка", "uz": "Janubiy Amerika"}),
        "ASIA": (["Asia"], {"en": "Asia", "ru": "Азия", "uz": "Osiyo"}),
        "EUR": (["Europe", "Eurasia", "EU"], {"en": "Europe & Eurasia", "ru": "Европа и Евразия", "uz": "Yevropa va Yevroosiyo"}),
        "AFR": (["Africa", "Sub-Saharan Africa", "North Africa"], {"en": "Africa", "ru": "Африка", "uz": "Afrika"}),
        "OCE": (["Oceania"], {"en": "Oceania", "ru": "Океания", "uz": "Okeaniya"}),
        "ME": (["Middle East"], {"en": "Middle East", "ru": "Ближний Восток", "uz": "Yaqin Şarq"}),
    }
    if code not in REGION_DEFS:
        return None
    region_filters, title_map = REGION_DEFS[code]
    dl = db_lang(lang)
    name_col = f"name_{dl}"
    t_lang = dl if dl in ("en", "ru", "uz") else "ru"
    with db_session() as conn:
        r_ph = ",".join("?" for _ in region_filters)
        members = [
            {"iso3": r["iso3"], "name": tr_text(r["name"], lang)}
            for r in conn.execute(
                f"SELECT iso3, {name_col} as name FROM countries WHERE region IN ({r_ph}) AND iso3 != 'ATA' ORDER BY {name_col}",
                region_filters,
            ).fetchall()
        ]
        isos = [m["iso3"] for m in members]
        if not isos:
            return None
        placeholders = ",".join("?" for _ in isos)

        rows = conn.execute(
            f"""
            SELECT s.mineral_id, s.stage, MAX(s.year) as yr, SUM(COALESCE(s.value, 0)) as total_val,
                   SUM(COALESCE(s.share_pct, 0)) as total_share, s.unit,
                   m.slug, m.symbol, m.name_en, m.name_ru, m.name_uz, m.category
            FROM stage_stats s
            JOIN minerals m ON m.id = s.mineral_id
            WHERE s.country_iso3 IN ({placeholders})
              AND s.status IN ('ok', 'estimated', 'zero')
              AND s.year = (SELECT MAX(s2.year) FROM stage_stats s2 WHERE s2.mineral_id=s.mineral_id AND s2.stage=s.stage)
            GROUP BY s.mineral_id, s.stage
            ORDER BY total_share DESC
            """,
            isos,
        ).fetchall()

        agg_minerals = [
            {
                "mineral_id": r["mineral_id"],
                "slug": r["slug"],
                "symbol": r["symbol"],
                "mineral_name": tr_text(r[name_col], lang),
                "category": r["category"],
                "stage": r["stage"],
                "year": r["yr"],
                "value": round(r["total_val"], 2),
                "unit": r["unit"],
                "share_pct": round(min(100.0, r["total_share"]), 2),
            }
            for r in rows
            if r["total_share"] > 0
        ]

        deposits_cnt = conn.execute(f"SELECT COUNT(*) FROM deposits WHERE country_iso3 IN ({placeholders})", isos).fetchone()[0]
        facilities_cnt = conn.execute(f"SELECT COUNT(*) FROM facilities WHERE country_iso3 IN ({placeholders})", isos).fetchone()[0]
        trade_usd = conn.execute(
            f"SELECT COALESCE(SUM(value_usd), 0) FROM trade_flows WHERE reporter_iso3 IN ({placeholders}) AND flow='export'",
            isos,
        ).fetchone()[0]

        return {
            "code": code,
            "title": tr_text(title_map[t_lang], lang),
            "members": members,
            "stats": agg_minerals,
            "deposits_count": deposits_cnt,
            "facilities_count": facilities_cnt,
            "total_export_usd": round(float(trade_usd or 0), 0),
        }


def compare_multi(
    isos: List[str],
    mineral_id: Optional[str] = None,
    year: Optional[int] = None,
    lists: str = "",
    mode: str = "any",
    lang: str = "ru",
) -> Dict[str, Any]:
    """Сравнение от 2 до 5 стран по 4 этапам и двусторонней торговле (Export BACI)."""
    dl = db_lang(lang)
    name_col = f"name_{dl}"
    clean_isos: List[str] = []
    for x in isos:
        iso = x.strip().upper()
        if iso and iso not in clean_isos:
            clean_isos.append(iso)
        if len(clean_isos) >= 5:
            break
    if len(clean_isos) < 2:
        clean_isos = ["CHN", "COD"]

    with db_session() as conn:
        ph = ",".join("?" for _ in clean_isos)
        c_rows = conn.execute(f"SELECT * FROM countries WHERE iso3 IN ({ph})", tuple(clean_isos)).fetchall()
        c_by_iso = {r["iso3"]: r for r in c_rows}
        countries_meta = [
            {
                "iso3": iso,
                "name": tr_text(c_by_iso[iso][name_col], lang),
                "lat": c_by_iso[iso]["lat"],
                "lon": c_by_iso[iso]["lon"],
            }
            for iso in clean_isos
            if iso in c_by_iso
        ]
        if len(countries_meta) < 2:
            return {"error": "Country not found"}

        valid_isos = [c["iso3"] for c in countries_meta]
        allowed = get_allowed_mineral_ids(conn, lists, mode)
        min_sql = "SELECT * FROM minerals"
        params: list = []
        if mineral_id and mineral_id != "all":
            min_sql += " WHERE id = ?"
            params.append(mineral_id)
        minerals = [dict(r) for r in conn.execute(min_sql, params).fetchall()]
        if allowed is not None:
            minerals = [m for m in minerals if m["id"] in allowed]

        stage_rows = []
        for m in minerals:
            mid = m["id"]
            for st in ("reserves", "mining", "processing"):
                vals = {}
                any_found = False
                for iso in valid_isos:
                    r = conn.execute(
                        "SELECT * FROM stage_stats WHERE mineral_id=? AND country_iso3=? AND stage=? "
                        + ("AND year=?" if year else "ORDER BY year DESC LIMIT 1"),
                        (mid, iso, st, year) if year else (mid, iso, st),
                    ).fetchone()
                    if r:
                        any_found = True
                        vals[iso] = {
                            "value": r["value"],
                            "share_pct": r["share_pct"],
                            "status": r["status"],
                            "unit": r["unit"],
                            "year": r["year"],
                            "source": r["source"],
                        }
                    else:
                        vals[iso] = {"value": None, "share_pct": None, "status": "na", "unit": m["base_unit"], "year": year or 2025, "source": ""}
                if any_found:
                    stage_rows.append({
                        "mineral_id": mid,
                        "mineral_symbol": m["symbol"],
                        "mineral_name": tr_text(m[name_col], lang),
                        "stage": st,
                        "values": vals,
                    })

        vph = ",".join("?" for _ in valid_isos)
        b_sql = f"""
            SELECT t.*, m.symbol, m.name_en, m.name_ru, m.name_uz,
                   c1.name_en AS rep_en, c1.name_ru AS rep_ru, c1.name_uz AS rep_uz,
                   c2.name_en AS par_en, c2.name_ru AS par_ru, c2.name_uz AS par_uz
            FROM trade_flows t
            JOIN minerals m ON m.id = t.mineral_id
            JOIN countries c1 ON c1.iso3 = t.reporter_iso3
            JOIN countries c2 ON c2.iso3 = t.partner_iso3
            WHERE t.reporter_iso3 IN ({vph}) AND t.partner_iso3 IN ({vph})
              AND t.reporter_iso3 != t.partner_iso3
              AND t.flow = 'export'
        """
        b_params: list = [*valid_isos, *valid_isos]
        if mineral_id and mineral_id != "all":
            b_sql += " AND t.mineral_id = ?"
            b_params.append(mineral_id)
        if year:
            b_sql += " AND t.year = ?"
            b_params.append(year)
        else:
            b_sql += " AND t.year = (SELECT MAX(t2.year) FROM trade_flows t2 WHERE t2.mineral_id = t.mineral_id)"
        b_sql += " ORDER BY t.value_usd DESC LIMIT 40"
        bilateral = conn.execute(b_sql, b_params).fetchall()

        return {
            "countries": countries_meta,
            "rows": stage_rows,
            "bilateral_trade": [
                {
                    **dict(r),
                    "mineral_name": tr_text(r[name_col], lang),
                    "reporter_name": tr_text(r[f"rep_{dl}"], lang),
                    "partner_name": tr_text(r[f"par_{dl}"], lang),
                }
                for r in bilateral
            ],
        }


def compare_minerals(slug_a: str, slug_b: str, lang: str = "ru") -> Dict[str, Any]:
    """Сравнение двух минералов бок о бок: HHI, EOL-RIR, CRMA 65%, прогнозы IEA, цены, ограничения OECD."""
    pa = get_mineral_profile(slug_a, lang=lang)
    pb = get_mineral_profile(slug_b, lang=lang)
    if not pa or not pb:
        return {"error": "Mineral not found"}

    def _summarize(p: Dict[str, Any]) -> Dict[str, Any]:
        m = p["mineral"]
        ana = p.get("analytics") or {}
        pr = p.get("prices") or []
        latest_pr = pr[-1] if pr else None
        prev_pr = pr[-2] if len(pr) >= 2 else None
        yoy = None
        if latest_pr and prev_pr and prev_pr.get("value"):
            yoy = round(((latest_pr["value"] - prev_pr["value"]) / prev_pr["value"]) * 100.0, 1)
        top_min = [
            {"iso3": x["country_iso3"], "name": x["country_name"], "share_pct": x["share_pct"]}
            for x in p["stages"]["mining"]["items"][:3]
            if x.get("share_pct") is not None
        ]
        top_proc = [
            {"iso3": x["country_iso3"], "name": x["country_name"], "share_pct": x["share_pct"]}
            for x in p["stages"]["processing"]["items"][:3]
            if x.get("share_pct") is not None
        ]
        return {
            "id": m["id"],
            "slug": m["slug"],
            "symbol": m["symbol"],
            "name": m["name"],
            "category": m["category"],
            "badges": [b["label"] for b in m.get("badges", [])],
            "hhi_mining": m["hhi_mining"]["score_10k"] if m.get("hhi_mining") else None,
            "hhi_processing": m["hhi_processing"]["score_10k"] if m.get("hhi_processing") else None,
            "composite_risk": m["composite_risk"]["score"] if m.get("composite_risk") else None,
            "eol_rir_pct": ana.get("eol_rir_pct"),
            "companionality_pct": ana.get("companionality_pct"),
            "substitutability": ana.get("substitutability"),
            "eu_crma_max_share_pct": ana.get("eu_crma_max_share_pct"),
            "eu_crma_top_name": ana.get("eu_crma_top_name"),
            "eu_crma_over_65": ana.get("eu_crma_over_65", False),
            "us_feoc_exposed": ana.get("us_feoc_exposed", False),
            "demand_growth_2040": ana.get("demand_growth_2040"),
            "iea_scenarios": ana.get("iea_scenarios") or {},
            "latest_price": latest_pr,
            "price_yoy_pct": yoy,
            "restrictions_count": len(p.get("restrictions", [])),
            "restricted_supply_pct": p.get("restricted_supply_pct", 0.0),
            "top_mining": top_min,
            "top_processing": top_proc,
        }

    return {"a": _summarize(pa), "b": _summarize(pb)}

