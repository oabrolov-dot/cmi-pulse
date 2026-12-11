"""
Внутренний REST API для фронтенда (раздел 8 Handoff + разделы 3-9, 12 ТЗ).
"""
import json
import time
from collections import defaultdict
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.config import API_RATE_LIMIT_PER_MIN, XLSX_RATE_LIMIT_PER_HOUR
from app.db import db_session
from app.i18n import db_lang, tr_text
from app.services.export_xlsx import generate_xlsx
from app.services.search import hybrid_search
from app.services.stats import (
    compare_countries,
    compare_minerals,
    compare_multi,
    get_choropleth_stats,
    get_country_profile,
    get_mineral_profile,
    get_region_profile,
    list_minerals,
)

router = APIRouter(prefix="/api", tags=["internal-api"])

_api_hits = defaultdict(list)
_xlsx_hits = defaultdict(list)


def _check_rate_limit(bucket: dict, ip: str, limit: int, window_sec: int) -> None:
    now = time.time()
    hits = [t for t in bucket[ip] if now - t < window_sec]
    if len(hits) >= limit:
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    hits.append(now)
    bucket[ip] = hits


@router.get("/minerals")
def api_minerals(
    request: Request,
    lang: str = "ru",
    lists: str = "",
    mode: str = "any",
    stage: str = "mining",
):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    return {"minerals": list_minerals(lang=lang, lists=lists, mode=mode, stage=stage)}


@router.get("/minerals/{slug}")
def api_mineral_profile(request: Request, slug: str, lang: str = "ru"):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    data = get_mineral_profile(slug, lang=lang)
    if not data:
        raise HTTPException(status_code=404, detail="Mineral not found")
    return data


@router.get("/countries")
@router.get("/v1/countries")
def api_countries(request: Request, lang: str = "ru"):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    col = f"name_{db_lang(lang)}"
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM countries WHERE iso3 != 'ATA' ORDER BY is_ca DESC, name_en").fetchall()
        return {
            "countries": [
                {
                    "iso3": r["iso3"],
                    "iso2": r["iso2"],
                    "name": tr_text(r[col], lang),
                    "region": r["region"],
                    "is_ca": bool(r["is_ca"]),
                    "lat": r["lat"],
                    "lon": r["lon"],
                }
                for r in rows
            ]
        }


@router.get("/countries/{iso3}")
def api_country_profile(request: Request, iso3: str, lang: str = "ru", lists: str = "", mode: str = "any"):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    data = get_country_profile(iso3, lang=lang, lists=lists, mode=mode)
    if not data:
        raise HTTPException(status_code=404, detail="Country not found")
    return data


@router.get("/stats")
def api_stats(
    request: Request,
    mineral: str = "li",
    stage: str = "mining",
    year: Optional[int] = None,
    lang: str = "ru",
):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    return get_choropleth_stats(mineral, stage=stage, year=year, lang=lang)


@router.get("/regions/{code}")
def api_region_profile(request: Request, code: str, lang: str = "ru"):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    data = get_region_profile(code, lang=lang)
    if not data:
        raise HTTPException(status_code=404, detail="Region not found")
    return data


@router.get("/trade")
def api_trade(
    request: Request,
    mineral: str = "co",
    year: int = 2024,
    lang: str = "ru",
    stage_form: str = "all",
    flow: str = "export",
):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    with db_session() as conn:
        flow_dir = "import" if flow == "import" else "export"
        sql = """
            SELECT t.*, c1.lat AS rep_lat, c1.lon AS rep_lon, c1.name_en AS rep_en, c1.name_ru AS rep_ru, c1.name_uz AS rep_uz,
                   c2.lat AS par_lat, c2.lon AS par_lon, c2.name_en AS par_en, c2.name_ru AS par_ru, c2.name_uz AS par_uz
            FROM trade_flows t
            JOIN countries c1 ON c1.iso3 = t.reporter_iso3
            JOIN countries c2 ON c2.iso3 = t.partner_iso3
            WHERE t.mineral_id = ? AND t.year = ? AND t.flow = ?
        """
        params: list = [mineral, year, flow_dir]
        if stage_form and stage_form != "all":
            sql += " AND t.stage_form = ?"
            params.append(stage_form)
        sql += " ORDER BY t.value_usd DESC"
        rows = conn.execute(sql, params).fetchall()
        dl = db_lang(lang)
        flows = []
        for r in rows:
            flows.append({
                "reporter_iso3": r["reporter_iso3"],
                "reporter_name": tr_text(r[f"rep_{dl}"], lang),
                "partner_iso3": r["partner_iso3"],
                "partner_name": tr_text(r[f"par_{dl}"], lang),
                "source_coords": [r["rep_lon"], r["rep_lat"]],
                "target_coords": [r["par_lon"], r["par_lat"]],
                "hs_code": r["hs_code"],
                "stage_form": r["stage_form"],
                "flow_view": flow,
                "value_usd": r["value_usd"],
                "net_weight_t": r["net_weight_t"],
                "element_weight_t": r["element_weight_t"],
                "source": r["source"],
            })
        return {"mineral": mineral, "year": year, "stage_form": stage_form, "flow": flow, "flows": flows}


@router.get("/map-points")
def api_map_points(request: Request, mineral: str = "", lists: str = "", mode: str = "any"):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    with db_session() as conn:
        deposits = [dict(r) for r in conn.execute("SELECT * FROM deposits").fetchall()]
        facilities = [dict(r) for r in conn.execute("SELECT * FROM facilities").fetchall()]
        restrictions = [dict(r) for r in conn.execute("SELECT * FROM restrictions").fetchall()]

    if mineral:
        deposits = [d for d in deposits if f'"{mineral}"' in d["minerals_json"]]
        facilities = [f for f in facilities if f'"{mineral}"' in f["minerals_json"]]
        restrictions = [r for r in restrictions if r["mineral_id"] == mineral]

    return {
        "deposits": [{**d, "minerals": json.loads(d["minerals_json"])} for d in deposits],
        "facilities": [{**f, "minerals": json.loads(f["minerals_json"])} for f in facilities],
        "restrictions": restrictions,
    }


@router.get("/compare")
def api_compare(
    request: Request,
    a: str = "CHN",
    b: str = "COD",
    mineral: str = "all",
    year: Optional[int] = None,
    lists: str = "",
    mode: str = "any",
    lang: str = "ru",
):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    return compare_countries(a, b, mineral_id=mineral, year=year, lists=lists, mode=mode, lang=lang)


@router.get("/compare-multi")
def api_compare_multi(
    request: Request,
    isos: str = "CHN,COD,AUS",
    mineral: str = "all",
    year: Optional[int] = None,
    lists: str = "",
    mode: str = "any",
    lang: str = "ru",
):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    iso_list = [x.strip().upper() for x in isos.split(",") if x.strip()]
    return compare_multi(iso_list, mineral_id=mineral, year=year, lists=lists, mode=mode, lang=lang)


@router.get("/compare-minerals")
def api_compare_minerals(
    request: Request,
    m1: str = "lithium",
    m2: str = "cobalt",
    lang: str = "ru",
):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    return compare_minerals(m1, m2, lang=lang)


@router.get("/v1/mineral/{slug}/trade.csv")
def api_mineral_trade_csv(request: Request, slug: str, year: Optional[int] = None, flow: str = "export"):
    import csv
    import io
    from fastapi.responses import Response

    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    flow_dir = "import" if flow == "import" else "export"
    with db_session() as conn:
        m = conn.execute("SELECT id, slug FROM minerals WHERE slug = ? OR id = ?", (slug, slug)).fetchone()
        if not m:
            raise HTTPException(status_code=404, detail="Mineral not found")
        mid = m["id"]
        sql = """
            SELECT t.year, t.flow, t.reporter_iso3, c1.name_en AS reporter_en,
                   t.partner_iso3, c2.name_en AS partner_en, t.hs_code, t.stage_form,
                   t.value_usd, t.net_weight_t, t.source
            FROM trade_flows t
            JOIN countries c1 ON c1.iso3 = t.reporter_iso3
            JOIN countries c2 ON c2.iso3 = t.partner_iso3
            WHERE t.mineral_id = ? AND t.flow = ?
        """
        params: list = [mid, flow_dir]
        if year:
            sql += " AND t.year = ?"
            params.append(year)
        sql += " ORDER BY t.year DESC, t.value_usd DESC"
        rows = conn.execute(sql, params).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["mineral_id", "year", "flow", "exporter_iso3", "exporter", "importer_iso3", "importer", "hs_code", "stage_form", "value_usd", "net_weight_t", "source"])
    for r in rows:
        writer.writerow([mid, r["year"], r["flow"], r["reporter_iso3"], r["reporter_en"], r["partner_iso3"], r["partner_en"], r["hs_code"], r["stage_form"], r["value_usd"], r["net_weight_t"], r["source"]])
    return Response(
        buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="cmi_{m["slug"]}_trade_{year or "all"}.csv"'},
    )


@router.get("/search")
def api_search(
    request: Request,
    q: str = "",
    lang: str = "ru",
    lists: str = "",
    mode: str = "any",
):
    _check_rate_limit(_api_hits, request.client.host if request.client else "local", API_RATE_LIMIT_PER_MIN, 60)
    return hybrid_search(q, lang=lang, lists=lists, mode=mode)


@router.get("/tours")
def api_tours(lang: str = "ru"):
    dl = db_lang(lang)
    col = f"title_{dl}"
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM tours").fetchall()
        out = []
        for r in rows:
            stops = json.loads(r["stops_json"])
            for s in stops:
                s["text"] = tr_text(s.get(f"text_{dl}", s.get("text_en", "")), lang)
            out.append({"id": r["id"], "slug": r["slug"], "title": tr_text(r[col], lang), "category": r["category"], "stops": stops})
        return {"tours": out}


@router.get("/scenarios")
def api_scenarios(lang: str = "ru"):
    dl = db_lang(lang)
    tcol = f"title_{dl}"
    dcol = f"description_{dl}"
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM scenarios").fetchall()
        return {
            "scenarios": [
                {
                    "id": r["id"],
                    "title": tr_text(r[tcol], lang),
                    "description": tr_text(r[dcol], lang),
                    "icon": r["icon"],
                    "layers": json.loads(r["layers_json"]),
                    "mineral_id": r["mineral_id"],
                    "stage": r["stage"],
                    "bbox": json.loads(r["bbox_json"]),
                }
                for r in rows
            ]
        }


@router.get("/pulse")
def api_pulse(lang: str = "ru"):
    dl = db_lang(lang)
    tcol = f"title_{dl}"
    scol = f"summary_{dl}"
    kind_map = {
        "en": {"price": "Price", "restriction": "Restriction", "news": "News"},
        "ru": {"price": "Цена", "restriction": "Ограничения", "news": "Новости"},
        "uz": {"price": "Narx", "restriction": "Çeklovlar", "news": "Yangiliklar"},
    }[dl]
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM pulse_items ORDER BY published_at DESC").fetchall()
        return {
            "items": [
                {
                    "id": r["id"],
                    "published_at": r["published_at"],
                    "kind": r["kind"],
                    "kind_label": tr_text(kind_map.get(r["kind"], r["kind"]), lang),
                    "mineral_id": r["mineral_id"],
                    "country_iso3": r["country_iso3"],
                    "title": tr_text(r[tcol], lang),
                    "summary": tr_text(r[scol], lang),
                    "delta_pct": r["delta_pct"],
                    "source": r["source"],
                }
                for r in rows
            ]
        }


@router.get("/export.xlsx")
def api_export_xlsx(
    request: Request,
    page: str = "map",
    lang: str = "ru",
    mineral: Optional[str] = None,
    country: Optional[str] = None,
    a: Optional[str] = None,
    b: Optional[str] = None,
    stage: Optional[str] = None,
    year: Optional[int] = None,
    lists: str = "",
    mode: str = "any",
):
    ip = request.client.host if request.client else "local"
    _check_rate_limit(_xlsx_hits, ip, XLSX_RATE_LIMIT_PER_HOUR, 3600)
    pair = [a, b] if a and b else None
    try:
        path = generate_xlsx(
            page=page,
            lang=lang,
            mineral_id=mineral,
            country_iso3=country,
            compare_pair=pair,
            stage=stage,
            year=year,
            lists=lists,
            mode=mode,
            view_url=str(request.url),
        )
    except ValueError as exc:
        if str(exc) == "ROW_LIMIT_EXCEEDED":
            raise HTTPException(status_code=400, detail="Сузьте фильтр: превышен лимит 100 000 строк")
        raise
    return FileResponse(
        path=str(path),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


@router.get("/v1/export.csv")
def api_export_csv(request: Request):
    """FEAT-04: Full open dataset download in long CSV format (CC BY 4.0)."""
    import csv
    import io
    from fastapi.responses import Response

    ip = request.client.host if request.client else "local"
    _check_rate_limit(_api_hits, ip, API_RATE_LIMIT_PER_MIN, 60)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["mineral_id", "stage", "country_iso3", "year", "value", "unit", "share_pct", "status", "source", "snapshot_version"])
    with db_session() as conn:
        for r in conn.execute(
            "SELECT mineral_id, stage, country_iso3, year, value, unit, share_pct, status, source, snapshot_version FROM stage_stats ORDER BY mineral_id, stage, year DESC, share_pct DESC"
        ).fetchall():
            writer.writerow([r["mineral_id"], r["stage"], r["country_iso3"], r["year"], r["value"], r["unit"], r["share_pct"], r["status"], r["source"], r["snapshot_version"]])
    return Response(
        buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="cmi_critical_minerals_2026_12.csv"'},
    )


@router.post("/report-error")
async def api_report_error(request: Request):
    """FEAT-10: Submit a data error report with page context."""
    ip = request.client.host if request.client else "local"
    _check_rate_limit(_api_hits, ip, 10, 60)
    body = await request.json()
    desc = str(body.get("description") or "").strip()
    if len(desc) < 5:
        raise HTTPException(status_code=400, detail="Description too short")
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO data_reports (page_url, mineral_id, country_iso3, stage, year, data_version, description, suggested_value, source_url, reporter_email)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(body.get("page_url") or "")[:500],
                str(body.get("mineral_id") or "")[:50],
                str(body.get("country_iso3") or "")[:10],
                str(body.get("stage") or "")[:30],
                int(body["year"]) if body.get("year") else None,
                str(body.get("data_version") or "2026.12")[:20],
                desc[:2000],
                str(body.get("suggested_value") or "")[:200],
                str(body.get("source_url") or "")[:500],
                str(body.get("reporter_email") or "")[:200],
            ),
        )
    return {"status": "ok"}
