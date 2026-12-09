"""
HTML-страницы и SEO-маршруты (раздел 2 Handoff + раздел 11 ТЗ):
- EN: /, /mineral/:slug, /country/:iso3, /compare, /minerals, /countries, /tours, /about, /manual
- RU: /ru/, /ru/mineral/:slug, ...
- UZ: /uz/, /uz/mineral/:slug, ...
- CMS: /admin
"""
import os
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pathlib import Path

from app.db import db_session
from app.i18n import get_translations
from app.services.stats import compare_countries, get_country_profile, get_mineral_profile, get_region_profile, list_minerals

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["pages"])


def _ctx(request: Request, lang: str, path_suffix: str, title: str, description: str = ""):
    t = get_translations(lang)
    prefix = "" if lang == "en" else f"/{lang}"
    return {
        "request": request,
        "lang": lang,
        "hreflang": "uz-Latn" if lang == "uz" else lang,
        "prefix": prefix,
        "path_suffix": path_suffix,
        "t": t,
        "page_title": title,
        "page_description": description or f"{t['site_title']} — {t['about_intro']}",
        "snapshot_date": "2026-12-09",
        "data_version": "2026.12",
    }


def _register_lang_routes(lang: str, prefix: str):
    @router.get(f"{prefix}/" if prefix else "/", response_class=HTMLResponse)
    def page_map(request: Request):
        t = get_translations(lang)
        ctx = _ctx(request, lang, "/", t["site_title"])
        ctx["home_minerals"] = [m for m in list_minerals(lang=lang) if m.get("is_popular")][:18]
        col = f"name_{lang}"
        with db_session() as conn:
            ctx["home_countries"] = [dict(r) for r in conn.execute(
                f"""
                SELECT c.iso3, c.{col} as name, c.region, c.is_ca,
                       COUNT(DISTINCT CASE WHEN s.status IN ('ok','estimated','zero') AND (COALESCE(s.value, 0) > 0 OR COALESCE(s.share_pct, 0) > 0) THEN s.mineral_id END) as mineral_count
                FROM countries c
                LEFT JOIN stage_stats s ON s.country_iso3 = c.iso3
                WHERE c.iso3 != 'ATA'
                GROUP BY c.iso3
                ORDER BY c.is_ca DESC, mineral_count DESC, c.{col}
                LIMIT 16
                """
            ).fetchall()]
        ctx["home_compare"] = compare_countries("CHN", "COD", mineral_id="all", lang=lang)
        return templates.TemplateResponse(request, "map.html", ctx)

    @router.get(f"{prefix}/mineral/{{slug}}", response_class=HTMLResponse)
    def page_mineral(request: Request, slug: str, year: int = 0):
        yr = year if year > 0 else None
        profile = get_mineral_profile(slug, lang=lang, year=yr)
        if not profile:
            raise HTTPException(status_code=404, detail="Mineral not found")
        m = profile["mineral"]
        ctx = _ctx(
            request,
            lang,
            f"/mineral/{slug}",
            f"{m['name']} ({m['symbol']}) — CMI",
            m["description"],
        )
        ctx["profile"] = profile
        return templates.TemplateResponse(request, "mineral.html", ctx)

    @router.get(f"{prefix}/country/{{iso3}}", response_class=HTMLResponse)
    def page_country(request: Request, iso3: str, lists: str = "", mode: str = "any", mineral: str = "", year: int = 0):
        yr = year if year > 0 else None
        profile = get_country_profile(iso3, lang=lang, lists=lists, mode=mode, year=yr)
        if not profile:
            raise HTTPException(status_code=404, detail="Country not found")
        c = profile["country"]
        ctx = _ctx(
            request,
            lang,
            f"/country/{c['iso3']}",
            f"{c['name']} ({c['iso3']}) — CMI",
            f"{c['name']} ({c['iso3']}) — {get_translations(lang)['countries_dir']}",
        )
        ctx["profile"] = profile
        ctx["filter_mineral"] = mineral
        ctx["lists"] = lists
        ctx["mode"] = mode
        return templates.TemplateResponse(request, "country.html", ctx)

    @router.get(f"{prefix}/compare", response_class=HTMLResponse)
    def page_compare(
        request: Request,
        a: str = "CHN",
        b: str = "COD",
        mineral: str = "all",
        year: int = 0,
        lists: str = "",
        mode: str = "any",
    ):
        a_up = a.upper()
        b_up = b.upper()
        if a_up == b_up:
            b_up = "AUS" if a_up == "COD" else "COD"
        yr = year if year > 0 else None
        data = compare_countries(a_up, b_up, mineral_id=mineral, year=yr, lists=lists, mode=mode, lang=lang)
        with db_session() as conn:
            col = f"name_{lang}"
            countries = [dict(r) for r in conn.execute(f"SELECT iso3, {col} as name FROM countries WHERE iso3 != 'ATA' ORDER BY {col}").fetchall()]
        minerals = list_minerals(lang=lang, lists=lists, mode=mode)
        ca_name = data.get("country_a", {}).get("name", a_up)
        cb_name = data.get("country_b", {}).get("name", b_up)
        cmp_word = get_translations(lang)["compare"]
        ctx = _ctx(request, lang, "/compare", f"{cmp_word}: {ca_name} vs {cb_name} — CMI", f"{cmp_word}: {ca_name} vs {cb_name}")
        ctx["compare_data"] = data
        ctx["countries"] = countries
        ctx["minerals"] = minerals
        ctx["a"] = a_up
        ctx["b"] = b_up
        ctx["mineral"] = mineral
        ctx["year"] = year
        ctx["lists"] = lists
        ctx["mode"] = mode
        return templates.TemplateResponse(request, "compare.html", ctx)

    @router.get(f"{prefix}/region/{{code}}", response_class=HTMLResponse)
    def page_region(request: Request, code: str):
        region = get_region_profile(code, lang=lang)
        if not region:
            raise HTTPException(status_code=404, detail="Region not found")
        ctx = _ctx(request, lang, f"/region/{region['code']}", f"{region['title']} — CMI")
        ctx["region"] = region
        return templates.TemplateResponse(request, "region.html", ctx)

    @router.get(f"{prefix}/minerals", response_class=HTMLResponse)
    def page_minerals(request: Request, lists: str = "", mode: str = "any"):
        ctx = _ctx(request, lang, "/minerals", f"{get_translations(lang)['minerals_dir']} — CMI")
        ctx["dir_kind"] = "minerals"
        ctx["items"] = list_minerals(lang=lang, lists=lists, mode=mode)
        return templates.TemplateResponse(request, "directory.html", ctx)

    @router.get(f"{prefix}/countries", response_class=HTMLResponse)
    def page_countries(request: Request):
        col = f"name_{lang}"
        reg_labels = {
            "en": {"Central Asia": "Central Asia", "EU": "EU", "North America": "North America", "South America": "South America", "Asia": "Asia", "Europe": "Europe", "Africa": "Africa", "Sub-Saharan Africa": "Sub-Saharan Africa", "North Africa": "North Africa", "Eurasia": "Eurasia", "Middle East": "Middle East", "Oceania": "Oceania"},
            "ru": {"Central Asia": "Центральная Азия", "EU": "ЕС", "North America": "Северная Америка", "South America": "Южная Америка", "Asia": "Азия", "Europe": "Европа", "Africa": "Африка", "Sub-Saharan Africa": "Африка южнее Сахары", "North Africa": "Северная Африка", "Eurasia": "Евразия", "Middle East": "Ближний Восток", "Oceania": "Океания"},
            "uz": {"Central Asia": "Markaziy Osiyo", "EU": "YI", "North America": "Şimoliy Amerika", "South America": "Janubiy Amerika", "Asia": "Osiyo", "Europe": "Yevropa", "Africa": "Afrika", "Sub-Saharan Africa": "Sahroi Kabir janubi", "North Africa": "Şimoliy Afrika", "Eurasia": "Yevroosiyo", "Middle East": "Yaqin Şarq", "Oceania": "Okeaniya"},
        }[lang]
        with db_session() as conn:
            rows = [dict(r) for r in conn.execute(
                f"""
                SELECT c.iso3, c.iso2, c.{col} as name, c.region, c.is_ca,
                       COUNT(DISTINCT CASE WHEN s.status IN ('ok','estimated','zero') AND (COALESCE(s.value, 0) > 0 OR COALESCE(s.share_pct, 0) > 0) THEN s.mineral_id END) as mineral_count,
                       (SELECT m.symbol FROM stage_stats s2 JOIN minerals m ON m.id=s2.mineral_id
                        WHERE s2.country_iso3=c.iso3 AND s2.share_pct IS NOT NULL
                        ORDER BY s2.share_pct DESC LIMIT 1) as top_symbol
                FROM countries c
                LEFT JOIN stage_stats s ON s.country_iso3 = c.iso3
                WHERE c.iso3 != 'ATA'
                GROUP BY c.iso3
                ORDER BY c.is_ca DESC, mineral_count DESC, c.{col}
                """
            ).fetchall()]
        for r in rows:
            r["region_label"] = reg_labels.get(r["region"], r["region"])
        ctx = _ctx(request, lang, "/countries", f"{get_translations(lang)['countries_dir']} — CMI")
        ctx["dir_kind"] = "countries"
        ctx["items"] = rows
        return templates.TemplateResponse(request, "directory.html", ctx)

    @router.get(f"{prefix}/tours", response_class=HTMLResponse)
    def page_tours(request: Request):
        col = f"title_{lang}"
        with db_session() as conn:
            rows = [dict(r) for r in conn.execute(f"SELECT id, slug, {col} as title, category FROM tours").fetchall()]
        ctx = _ctx(request, lang, "/tours", f"{get_translations(lang)['tours']} — CMI")
        ctx["dir_kind"] = "tours"
        ctx["items"] = rows
        return templates.TemplateResponse(request, "directory.html", ctx)

    @router.get(f"{prefix}/about", response_class=HTMLResponse)
    def page_about(request: Request):
        ctx = _ctx(request, lang, "/about", f"{get_translations(lang)['about']} — CMI")
        ctx["info_kind"] = "about"
        return templates.TemplateResponse(request, "info.html", ctx)

    @router.get(f"{prefix}/manual", response_class=HTMLResponse)
    def page_manual(request: Request):
        ctx = _ctx(request, lang, "/manual", f"{get_translations(lang)['manual']} — CMI")
        ctx["info_kind"] = "manual"
        return templates.TemplateResponse(request, "info.html", ctx)

    @router.get(f"{prefix}/methodology", response_class=HTMLResponse)
    def page_methodology(request: Request):
        title = {"en": "Methodology", "ru": "Методология", "uz": "Metodologiya"}[lang]
        ctx = _ctx(request, lang, "/methodology", f"{title} — CMI")
        ctx["info_kind"] = "methodology"
        with db_session() as conn:
            ctx["hs_mappings"] = [dict(r) for r in conn.execute("SELECT hm.*, m.symbol FROM hs_mapping hm JOIN minerals m ON m.id=hm.mineral_id ORDER BY m.symbol, hm.hs_code LIMIT 100").fetchall()]
            ctx["crit_lists"] = [dict(r) for r in conn.execute("SELECT * FROM critical_list ORDER BY issuer, version_year DESC").fetchall()]
        return templates.TemplateResponse(request, "info.html", ctx)

    @router.get(f"{prefix}/data", response_class=HTMLResponse)
    def page_data(request: Request):
        title = {"en": "Open Data & API", "ru": "Открытые данные и API", "uz": "Ochiq ma'lumotlar va API"}[lang]
        ctx = _ctx(request, lang, "/data", f"{title} — CMI")
        ctx["info_kind"] = "data"
        return templates.TemplateResponse(request, "info.html", ctx)

    @router.get(f"{prefix}/changelog", response_class=HTMLResponse)
    def page_changelog(request: Request):
        title = {"en": "Data Changelog", "ru": "Журнал версий данных", "uz": "Ma'lumotlar tarixi"}[lang]
        ctx = _ctx(request, lang, "/changelog", f"{title} — CMI")
        ctx["info_kind"] = "changelog"
        return templates.TemplateResponse(request, "info.html", ctx)


_register_lang_routes("en", "")
_register_lang_routes("ru", "/ru")
_register_lang_routes("uz", "/uz")


@router.get("/admin", response_class=HTMLResponse)
def page_admin(request: Request):
    return templates.TemplateResponse(request, "admin.html", _ctx(request, "ru", "/admin", "CMI CMS Admin"))


@router.get("/googledc84bf2788dfeb16.html")
def google_verification():
    return Response("google-site-verification: googledc84bf2788dfeb16.html", media_type="text/html")


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    return RedirectResponse("/static/img/logo.svg", status_code=301)


@router.get("/en/", include_in_schema=False)
@router.get("/en/{rest:path}", include_in_schema=False)
def redirect_en_prefix(rest: str = ""):
    target = f"/{rest}" if rest else "/"
    return RedirectResponse(target, status_code=301)


def _get_base_url(request: Request) -> str:
    env_url = os.getenv("SITE_URL", "").strip().rstrip("/")
    if env_url:
        return env_url
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc))
    return f"{proto}://{host}".rstrip("/")


@router.get("/robots.txt")
def robots_txt(request: Request):
    base = _get_base_url(request)
    return Response(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", media_type="text/plain")


@router.get("/sitemap.xml")
def sitemap(request: Request):
    base = _get_base_url(request)
    with db_session() as conn:
        minerals = [r["slug"] for r in conn.execute("SELECT slug FROM minerals").fetchall()]
        countries = [r["iso3"] for r in conn.execute("SELECT iso3 FROM countries WHERE iso3 != 'ATA'").fetchall()]
    urls = []
    static_paths = ["/", "/compare", "/minerals", "/countries", "/tours", "/about", "/manual", "/methodology", "/data", "/changelog"]
    regions = ["CA", "EU", "NA", "SA", "ASIA", "EUR", "AFR", "OCE", "ME"]
    for pref in ("", "/ru", "/uz"):
        for p in static_paths:
            urls.append(f"{pref}{p}")
        for rg in regions:
            urls.append(f"{pref}/region/{rg}")
        for s in minerals:
            urls.append(f"{pref}/mineral/{s}")
        for c in countries:
            urls.append(f"{pref}/country/{c}")
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        xml.append(f"  <url><loc>{base}{u}</loc><lastmod>2026-12-09</lastmod></url>")
    xml.append("</urlset>")
    return Response("\n".join(xml), media_type="application/xml")
