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


def test_trade_filters_by_selected_year():
    prof_2015 = get_mineral_profile("cobalt", lang="ru", year=2015)
    assert prof_2015["trade"]["trade_year"] == 2015
    assert all(f["year"] == 2015 for f in prof_2015["trade"]["flows"])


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
    assert hybrid_search("%", lang="ru")["results"] == []


def test_data01_us_2025_60_minerals_and_distinct_risks():
    with db_session() as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM critical_list_item WHERE list_id='us-2025'").fetchone()[0]
        assert cnt == 60
        m_cnt = conn.execute("SELECT COUNT(*) FROM minerals").fetchone()[0]
        r_cnt = conn.execute("SELECT COUNT(DISTINCT risk_note_ru) FROM minerals").fetchone()[0]
        assert m_cnt == r_cnt


def test_regions_404_redirects_and_research_routes():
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

    for p in ("/ru/methodology", "/ru/data", "/ru/changelog", "/api/v1/export.csv", "/sitemap.xml", "/robots.txt"):
        assert client.get(p).status_code == 200
