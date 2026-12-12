import xml.etree.ElementTree as ET
from fastapi.testclient import TestClient
from app.main import app
from app.db import db_session
from app.services.search import hybrid_search
from app.services.stats import list_minerals, get_mineral_profile, get_country_profile

client = TestClient(app)


def test_no_trade_duplicates_in_db_and_profiles():
    with db_session() as conn:
        total = conn.execute("SELECT COUNT(*) FROM trade_flows").fetchone()[0]
        distinct = conn.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT mineral_id, reporter_iso3, partner_iso3, hs_code, year, flow FROM trade_flows)"
        ).fetchone()[0]
        assert total == distinct and total > 0

    prof = get_mineral_profile("cobalt", lang="ru")
    flows = prof["trade"]["flows"]
    keys = [(f["reporter_iso3"], f["partner_iso3"], f["hs_code"], f["year"], f["flow"]) for f in flows]
    assert len(keys) == len(set(keys))


def test_buyer_dependency_not_stubbed_20pct():
    prof = get_mineral_profile("cobalt", lang="ru")
    deps = prof["buyer_dependencies"]
    assert deps
    assert not all(d["dependency_pct"] == 20.0 for d in deps)


def test_trade_filters_by_selected_year_and_hs_mapping():
    prof_2015 = get_mineral_profile("cobalt", lang="ru", year=2015)
    assert prof_2015["trade"]["trade_year"] == 2015
    assert all(f["year"] == 2015 for f in prof_2015["trade"]["flows"])

    # DATA-02: DRC cobalt 2024 intermediate export mapped to 282200 chemical; 2025 mirror import COD->CHN (810520) present
    prof_co24 = get_mineral_profile("cobalt", lang="ru", year=2024)
    cod_flows24 = [f for f in prof_co24["trade"]["flows"] if f["reporter_iso3"] == "COD"]
    assert cod_flows24 and any(f["hs_code"] in ("282200", "810520") and f["stage_form"] == "chemical" for f in cod_flows24)
    prof_co = get_mineral_profile("cobalt", lang="ru")
    assert any(f["reporter_iso3"] == "COD" and f["partner_iso3"] == "CHN" and f["value_usd"] > 1e9 for f in prof_co["trade"]["flows"])


def test_processing_minerals_not_marked_no_data():
    mins = {m["id"]: m for m in list_minerals(lang="ru", stage="mining")}
    for mid in ("si", "bi", "hf", "in", "cd", "mg", "se", "sc", "te"):
        assert mins[mid]["is_popular"] is True
        assert mins[mid]["top_country"] is not None


def test_uzb_next_stage_no_fake_zero_for_na():
    prof = get_country_profile("UZB", lang="ru")
    for item in prof["next_stage_potential"]:
        if item["processing_status"] == "na":
            assert item["processing_share"] is None
    resp = client.get("/ru/country/UZB")
    assert resp.status_code == 200
    assert "Переработка: нет данных" in resp.text


def test_bug08_search_ranking_and_escaping():
    assert hybrid_search("Co", lang="ru")["results"][0]["id"] == "co"
    assert hybrid_search("Cobalt", lang="ru")["results"][0]["id"] == "co"
    assert hybrid_search("li", lang="ru")["results"][0]["id"] == "li"
    assert hybrid_search("REE", lang="ru")["results"][0]["id"] == "ree"
    assert hybrid_search("уран", lang="ru")["results"][0]["id"] == "u"
    assert "Almalyk" in hybrid_search("Алмалык", lang="ru")["results"][0]["title"]
    assert hybrid_search("%", lang="ru")["results"] == []


def test_data01_us_2025_60_minerals_and_distinct_risks():
    with db_session() as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM critical_list_item WHERE list_id='us-2025'").fetchone()[0]
        assert cnt == 60
        m_cnt = conn.execute("SELECT COUNT(*) FROM minerals").fetchone()[0]
        r_cnt = conn.execute("SELECT COUNT(DISTINCT risk_note_ru) FROM minerals").fetchone()[0]
        assert m_cnt == r_cnt
        # Share sum check per (mineral_id, stage, year) <= 105% (rounding tolerance)
        bad_sums = conn.execute(
            """
            SELECT mineral_id, stage, year, SUM(share_pct) as tot
            FROM stage_stats
            WHERE status IN ('ok', 'estimated', 'zero') AND share_pct IS NOT NULL
            GROUP BY mineral_id, stage, year
            HAVING tot > 105.0
            """
        ).fetchall()
        assert not bad_sums


def test_regions_404_redirects_uz_cyrl_and_research_routes():
    for rg in ("CA", "EU", "NA", "SA", "ASIA", "EUR", "AFR", "OCE"):
        assert client.get(f"/ru/region/{rg}").status_code == 200

    assert client.get("/en/", follow_redirects=False).status_code == 301
    assert client.get("/favicon.ico", follow_redirects=False).status_code == 301

    r404 = client.get("/ru/nonexistent-page-xyz")
    assert r404.status_code == 404
    assert "text/html" in r404.headers["content-type"]

    r404_api = client.get("/api/nonexistent-endpoint")
    assert r404_api.status_code == 404
    assert "application/json" in r404_api.headers["content-type"]

    for p in ("/ru/methodology", "/ru/data", "/ru/changelog", "/api/v1/export.csv", "/sitemap.xml", "/robots.txt", "/rss.xml"):
        assert client.get(p).status_code == 200

    # FEAT-11 uz-Cyrl routes
    for p in ("/uz-cyrl/", "/uz-cyrl/mineral/lithium", "/uz-cyrl/country/UZB", "/uz-cyrl/methodology"):
        r = client.get(p)
        assert r.status_code == 200
        assert "Литий" in r.text or "Ўзбекистон" in r.text or "Методология" in r.text


def test_tech_headers_local_vendors_and_ru_i18n_audit():
    st = client.get("/static/css/app.css?v=20261209")
    assert st.status_code == 200
    assert "immutable" in st.headers.get("cache-control", "")

    sm = client.get("/sitemap.xml")
    assert sm.status_code == 200
    root = ET.fromstring(sm.text)
    locs = [el.text for el in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert len(locs) > 200

    forbidden_en_in_ru = [
        "Import share from",
        "STOP 1 OF 3",
        "REGIONAL BLOC",
        "Toggle color theme",
        "Collapse layers panel",
        "NEXT ▶",
        "◀ PREV",
    ]
    for path in ("/ru/", "/ru/mineral/lithium", "/ru/country/UZB", "/ru/region/CA", "/ru/compare", "/ru/countries"):
        r = client.get(path)
        assert r.status_code == 200
        assert "cdn.jsdelivr.net" not in r.text
        assert "unpkg.com" not in r.text
        assert "{{" not in r.text
        for bad in forbidden_en_in_ru:
            assert bad not in r.text, f"Found untranslated '{bad}' on {path}"


def test_real_open_datasets_and_peer_analytics():
    with db_session() as conn:
        demo_cnt = conn.execute("SELECT COUNT(*) FROM trade_flows WHERE source LIKE '%demo%'").fetchone()[0]
        baci_cnt = conn.execute("SELECT COUNT(*) FROM trade_flows WHERE source LIKE '%CEPII BACI%'").fetchone()[0]
        oecd_cnt = conn.execute("SELECT COUNT(*) FROM restrictions WHERE source LIKE '%OECD%'").fetchone()[0]
        ana_cnt = conn.execute("SELECT COUNT(*) FROM mineral_analytics").fetchone()[0]
        assert demo_cnt == 0
        assert baci_cnt > 5000
        assert oecd_cnt > 200
        assert ana_cnt >= 28

    # Export vs Mirror Import split + Matrix + Analytics on cobalt & lithium
    prof = get_mineral_profile("lithium", lang="ru")
    assert prof["analytics"] is not None
    assert prof["analytics"]["eol_rir_pct"] is not None
    assert prof["analytics"]["iea_scenarios"].get("APS_2040") is not None
    assert prof["trade"]["matrix"]["exporters"]
    assert all(f["flow"] == "export" for f in prof["trade"]["flows"])
    assert all(f["flow"] == "import" for f in prof["trade"]["flows_import"])

    # API Trade direction split + CSV endpoint
    r_exp = client.get("/api/trade?mineral=co&year=2025&flow=export")
    r_imp = client.get("/api/trade?mineral=co&year=2025&flow=import")
    assert r_exp.status_code == 200 and r_imp.status_code == 200
    assert all(x["flow_view"] == "export" for x in r_exp.json()["flows"])
    assert all(x["flow_view"] == "import" for x in r_imp.json()["flows"])

    r_csv = client.get("/api/v1/mineral/cobalt/trade.csv?year=2025")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert "exporter_iso3" in r_csv.text

    # 3-5 country multi-compare + mineral-vs-mineral compare
    r_mc = client.get("/api/compare-multi?isos=CHN,COD,AUS,UZB&lang=ru")
    assert r_mc.status_code == 200
    assert [c["iso3"] for c in r_mc.json()["countries"]] == ["CHN", "COD", "AUS", "UZB"]

    r_mc_html = client.get("/ru/compare?isos=CHN,COD,AUS,UZB")
    assert r_mc_html.status_code == 200
    for iso in ("CHN", "COD", "AUS", "UZB"):
        assert iso in r_mc_html.text

    r_min_cmp = client.get("/api/compare-minerals?m1=lithium&m2=cobalt&lang=ru")
    assert r_min_cmp.status_code == 200
    assert r_min_cmp.json()["a"]["id"] == "li"
    assert r_min_cmp.json()["b"]["id"] == "co"

    r_min_html = client.get("/ru/compare?tab=minerals&m1=lithium&m2=cobalt")
    assert r_min_html.status_code == 200
    assert "Литий" in r_min_html.text and "Кобальт" in r_min_html.text


def test_all_264_mineral_urls_and_mcs2026_integrity():
    # Automated URL sweep: ALL 66 minerals x 4 languages must return HTTP 200 (zero 500s)
    with db_session() as conn:
        slugs = [r["slug"] for r in conn.execute("SELECT slug FROM minerals ORDER BY id").fetchall()]
        assert len(slugs) >= 66
        # Zero unit mismatches across all minerals
        u_mix = conn.execute("SELECT mineral_id, COUNT(DISTINCT unit) as c FROM stage_stats GROUP BY mineral_id HAVING c > 1").fetchall()
        assert not u_mix, f"Mixed units found: {[dict(x) for x in u_mix]}"
        # Zero CA stub URLs
        stubs = conn.execute("SELECT id, source_url FROM critical_list WHERE source_url IN ('https://gov.uz/', 'https://gov.kz/', 'https://gov.kg/', 'https://tj/', 'https://tm/', 'https://cbd.minjust.gov.kg/', 'https://mmk.tj/', 'https://minjust.gov.tm/')").fetchall()
        assert not stubs, f"Stub URLs still present: {[dict(x) for x in stubs]}"
        # Zero CMA Historical volume-less rows in stage_stats / CSV export
        cma_null = conn.execute("SELECT COUNT(*) FROM stage_stats WHERE source LIKE '%CMA Historical%'").fetchone()[0]
        assert cma_null == 0
        # Zero >=100x unit jumps within same (mineral_id, stage, country_iso3) time series
        srows = conn.execute("SELECT mineral_id, stage, country_iso3, year, value FROM stage_stats WHERE value IS NOT NULL AND value > 0 ORDER BY mineral_id, stage, country_iso3, year").fetchall()
        by_k = {}
        for r in srows:
            by_k.setdefault((r["mineral_id"], r["stage"], r["country_iso3"]), []).append(r["value"])
        for k, vals in by_k.items():
            for i in range(1, len(vals)):
                assert max(vals[i] / vals[i - 1], vals[i - 1] / vals[i]) < 100, f"Unit jump on {k}: {vals}"
        # HS 810520 consistency & Uranium Red Book year
        hs_co = conn.execute("SELECT stage_form FROM hs_mapping WHERE mineral_id='co' AND hs_code='810520'").fetchone()
        assert hs_co and hs_co["stage_form"] == "concentrate"
        u_res = conn.execute("SELECT MAX(year) FROM stage_stats WHERE mineral_id='u' AND stage='reserves'").fetchone()[0]
        assert u_res == 2021
        # No duplicate Sautbay deposit & enriched Uzbekistan profile
        saut = conn.execute("SELECT id FROM deposits WHERE country_iso3='UZB' AND name LIKE '%Sautbay%'").fetchall()
        assert len(saut) == 1
        assert conn.execute("SELECT COUNT(*) FROM deposits WHERE country_iso3='UZB'").fetchone()[0] >= 6

    for prefix in ("", "/ru", "/uz", "/uz-cyrl"):
        for slug in slugs:
            r = client.get(f"{prefix}/mineral/{slug}")
            assert r.status_code == 200, f"Status {r.status_code} on {prefix}/mineral/{slug}"

    # Verify USGS MCS 2026 true 2025 Lithium ranking (AUS 1st, CHN 2nd, CHL 3rd) & 37M t reserves
    li = get_mineral_profile("lithium", lang="ru")
    top3_li = [x["country_iso3"] for x in li["stages"]["mining"]["items"][:3]]
    assert top3_li == ["AUS", "CHN", "CHL"]
    assert li["stages"]["reserves"]["items"][0]["world_total"] == 37000000.0

    # Verify USGS MCS 2026 Cobalt 2025 (DRC ~74%, Indonesia ~14%) & Buyer Simulator COD->CHN
    co = get_mineral_profile("cobalt", lang="ru")
    assert co["stages"]["mining"]["items"][0]["country_iso3"] == "COD"
    assert co["stages"]["mining"]["items"][0]["share_pct"] >= 70.0
    assert co["trade"]["weight_completeness_pct"] == 100
    assert any(d["exporter_iso3"] == "COD" and d["importer_iso3"] == "CHN" and d["dependency_pct"] > 50 for d in co["buyer_dependencies"])

    # Verify UZB RU page localization & trade depth
    r_uzb = client.get("/ru/country/UZB")
    assert r_uzb.status_code == 200
    vis_html = r_uzb.text.split("window.KVM_I18N")[0]
    assert "Центральная Азия" in vis_html
    assert "Central Asia" not in vis_html
    assert ">smelter<" not in vis_html.lower()
    assert ">licence<" not in vis_html.lower()


