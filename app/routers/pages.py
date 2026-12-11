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
from app.i18n import db_lang, get_translations, tr_text
from app.services.stats import (
    NON_ISO_TERRITORIES,
    compare_countries,
    compare_minerals,
    compare_multi,
    get_country_profile,
    get_mineral_profile,
    get_region_profile,
    list_country_cards,
    list_minerals,
)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["pages"])


def _ctx(request: Request, lang: str, path_suffix: str, title: str, description: str = ""):
    t = get_translations(lang)
    prefix = "" if lang == "en" else f"/{lang}"
    return {
        "request": request,
        "lang": lang,
        "hreflang": "uz-Cyrl" if lang == "uz-cyrl" else ("uz-Latn" if lang == "uz" else lang),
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
        all_mins = list_minerals(lang=lang)
        ctx["total_minerals_count"] = len(all_mins)
        ctx["home_minerals"] = [m for m in all_mins if m.get("is_popular")][:18]
        all_cnt = list_country_cards(lang=lang)
        ctx["total_countries_count"] = len([c for c in all_cnt if c["is_official_iso"] and c["has_data"]])
        ctx["home_countries"] = [c for c in all_cnt if c["is_official_iso"] and c["has_data"]][:16]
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
        isos: str = "",
        tab: str = "countries",
        m1: str = "lithium",
        m2: str = "cobalt",
        mineral: str = "all",
        year: int = 0,
        lists: str = "",
        mode: str = "any",
    ):
        a_up = a.upper()
        b_up = b.upper()
        if a_up == b_up:
            b_up = "AUS" if a_up == "COD" else "COD"
        iso_list = [x.strip().upper() for x in isos.split(",") if x.strip()] if isos else [a_up, b_up]
        if len(iso_list) < 2:
            iso_list = [a_up, b_up]
        iso_list = list(dict.fromkeys(iso_list))[:5]
        if len(iso_list) < 2:
            iso_list = ["CHN", "COD"]
        yr = year if year > 0 else None
        data = compare_countries(iso_list[0], iso_list[1], mineral_id=mineral, year=yr, lists=lists, mode=mode, lang=lang)
        multi_data = compare_multi(iso_list, mineral_id=mineral, year=yr, lists=lists, mode=mode, lang=lang)
        mineral_cmp = compare_minerals(m1, m2, lang=lang) if tab == "minerals" else compare_minerals(m1, m2, lang=lang)
        with db_session() as conn:
            col = f"name_{db_lang(lang)}"
            non_iso_ph = ",".join("?" for _ in NON_ISO_TERRITORIES)
            countries = [
                {"iso3": r["iso3"], "name": tr_text(r["name"], lang), "region": r["region"]}
                for r in conn.execute(
                    f"SELECT iso3, {col} as name, region FROM countries WHERE iso3 NOT IN ({non_iso_ph}) ORDER BY {col}",
                    tuple(NON_ISO_TERRITORIES),
                ).fetchall()
            ]
        minerals = list_minerals(lang=lang, lists=lists, mode=mode)
        names_title = " vs ".join(c["name"] for c in multi_data.get("countries", [])[:3])
        cmp_word = get_translations(lang)["compare"]
        ctx = _ctx(request, lang, "/compare", f"{cmp_word}: {names_title} — CMI", f"{cmp_word}: {names_title}")
        ctx["compare_data"] = data
        ctx["multi_data"] = multi_data
        ctx["mineral_cmp"] = mineral_cmp
        ctx["isos"] = iso_list
        ctx["isos_str"] = ",".join(iso_list)
        ctx["active_tab"] = "minerals" if tab == "minerals" else "countries"
        ctx["m1"] = m1
        ctx["m2"] = m2
        ctx["countries"] = countries
        ctx["minerals"] = minerals
        ctx["a"] = iso_list[0]
        ctx["b"] = iso_list[1]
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
        dl = db_lang(lang)
        reg_labels = {
            "en": {"Central Asia": "Central Asia", "EU": "EU", "North America": "North America", "South America": "South America", "Asia": "Asia", "Europe": "Europe", "Africa": "Africa", "Sub-Saharan Africa": "Sub-Saharan Africa", "North Africa": "North Africa", "Eurasia": "Eurasia", "Middle East": "Middle East", "Oceania": "Oceania"},
            "ru": {"Central Asia": "Центральная Азия", "EU": "ЕС", "North America": "Северная Америка", "South America": "Южная Америка", "Asia": "Азия", "Europe": "Европа", "Africa": "Африка", "Sub-Saharan Africa": "Африка южнее Сахары", "North Africa": "Северная Африка", "Eurasia": "Евразия", "Middle East": "Ближний Восток", "Oceania": "Океания"},
            "uz": {"Central Asia": "Markaziy Osiyo", "EU": "YI", "North America": "Şimoliy Amerika", "South America": "Janubiy Amerika", "Asia": "Osiyo", "Europe": "Yevropa", "Africa": "Afrika", "Sub-Saharan Africa": "Sahroi Kabir janubi", "North Africa": "Şimoliy Afrika", "Eurasia": "Yevroosiyo", "Middle East": "Yaqin Şarq", "Oceania": "Okeaniya"},
        }[dl]
        rows = list_country_cards(lang=lang)
        for r in rows:
            r["region_label"] = tr_text(reg_labels.get(r["region"], r["region"]), lang)
        ctx = _ctx(request, lang, "/countries", f"{get_translations(lang)['countries_dir']} — CMI")
        ctx["dir_kind"] = "countries"
        ctx["items"] = [r for r in rows if r["is_official_iso"] and r["has_data"]]
        ctx["other_items"] = [r for r in rows if not (r["is_official_iso"] and r["has_data"])]
        ctx["reg_labels"] = reg_labels
        return templates.TemplateResponse(request, "directory.html", ctx)

    @router.get(f"{prefix}/tours", response_class=HTMLResponse)
    def page_tours(request: Request):
        dl = db_lang(lang)
        col = f"title_{dl}"
        with db_session() as conn:
            rows = [{"id": r["id"], "slug": r["slug"], "title": tr_text(r["title"], lang), "category": r["category"]} for r in conn.execute(f"SELECT id, slug, {col} as title, category FROM tours").fetchall()]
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
        dl = db_lang(lang)
        title = tr_text({"en": "Methodology", "ru": "Методология", "uz": "Metodologiya"}[dl], lang)
        ctx = _ctx(request, lang, "/methodology", f"{title} — CMI")
        ctx["info_kind"] = "methodology"
        with db_session() as conn:
            ctx["hs_mappings"] = [dict(r) for r in conn.execute("SELECT hm.*, m.symbol FROM hs_mapping hm JOIN minerals m ON m.id=hm.mineral_id ORDER BY m.symbol, hm.hs_code LIMIT 100").fetchall()]
            ctx["crit_lists"] = [{**dict(r), "display_title": tr_text(r[f"title_{dl}"] or r["title_en"], lang)} for r in conn.execute("SELECT * FROM critical_list ORDER BY issuer, version_year DESC").fetchall()]
        return templates.TemplateResponse(request, "info.html", ctx)

    @router.get(f"{prefix}/data", response_class=HTMLResponse)
    def page_data(request: Request):
        dl = db_lang(lang)
        title = tr_text({"en": "Open Data & API", "ru": "Открытые данные и API", "uz": "Ochiq ma'lumotlar va API"}[dl], lang)
        ctx = _ctx(request, lang, "/data", f"{title} — CMI")
        ctx["info_kind"] = "data"
        return templates.TemplateResponse(request, "info.html", ctx)

    @router.get(f"{prefix}/changelog", response_class=HTMLResponse)
    def page_changelog(request: Request):
        dl = db_lang(lang)
        title = tr_text({"en": "Data Changelog", "ru": "Журнал версий данных", "uz": "Ma'lumotlar tarixi"}[dl], lang)
        ctx = _ctx(request, lang, "/changelog", f"{title} — CMI")
        ctx["info_kind"] = "changelog"
        return templates.TemplateResponse(request, "info.html", ctx)


_register_lang_routes("en", "")
_register_lang_routes("ru", "/ru")
_register_lang_routes("uz", "/uz")
_register_lang_routes("uz-cyrl", "/uz-cyrl")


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


@router.get("/rss.xml")
def pulse_rss(request: Request):
    """FEAT-09: RSS 2.0 feed for CMI Pulse updates."""
    base = _get_base_url(request)
    with db_session() as conn:
        items = [dict(r) for r in conn.execute("SELECT * FROM pulse_items ORDER BY published_at DESC LIMIT 20").fetchall()]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0"><channel>',
           '<title>CMI — Critical Minerals Intelligence Pulse</title>',
           f'<link>{base}/</link>',
           '<description>Critical minerals supply chain updates, prices, and trade policies.</description>']
    for it in items:
        link = it["source"] if (it["source"] or "").startswith("http") else f"{base}/"
        xml.append(f"<item><title>{it['title_en']}</title><link>{link}</link><description>{it['summary_en']}</description><pubDate>{it['published_at']}</pubDate></item>")
    xml.append("</channel></rss>")
    return Response("\n".join(xml), media_type="application/rss+xml; charset=utf-8")


@router.get("/sitemap.xml")
def sitemap(request: Request):
    base = _get_base_url(request)
    with db_session() as conn:
        minerals = [r["slug"] for r in conn.execute("SELECT slug FROM minerals").fetchall()]
        non_iso_ph = ",".join("?" for _ in NON_ISO_TERRITORIES)
        countries = [r["iso3"] for r in conn.execute(f"SELECT iso3 FROM countries WHERE iso3 NOT IN ({non_iso_ph})", tuple(NON_ISO_TERRITORIES)).fetchall()]
    urls = []
    static_paths = ["/", "/compare", "/minerals", "/countries", "/tours", "/about", "/manual", "/methodology", "/data", "/changelog"]
    regions = ["CA", "EU", "NA", "SA", "ASIA", "EUR", "AFR", "OCE", "ME"]
    for pref in ("", "/ru", "/uz", "/uz-cyrl"):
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
