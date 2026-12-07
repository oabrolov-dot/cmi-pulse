from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_pages_en_ru_uz_and_profiles():
    for url in ("/", "/ru/", "/uz/", "/mineral/lithium", "/ru/country/UZB", "/compare?a=CHN&b=COD", "/admin", "/robots.txt", "/sitemap.xml"):
        r = client.get(url)
        assert r.status_code == 200, f"Failed {url}: {r.status_code}"
    ru_min = client.get("/ru/mineral/lithium").text
    assert "Цепочка поставок" in ru_min
    assert "Critical Minerals Intelligence" in ru_min
    uz_cmp = client.get("/uz/compare?a=CHN&b=COD").text
    assert "4 bosqiç" in uz_cmp


def test_all_countries_and_minerals_loaded():
    countries = client.get("/api/countries?lang=ru").json()["countries"]
    minerals = client.get("/api/minerals?lang=ru").json()["minerals"]
    assert len(countries) >= 170
    assert len(minerals) >= 55


def test_critical_lists_filter():
    r_all = client.get("/api/minerals?lang=ru").json()["minerals"]
    r_ca = client.get("/api/minerals?lang=ru&lists=ca").json()["minerals"]
    r_all_mode = client.get("/api/minerals?lang=ru&lists=us,ca&mode=all").json()["minerals"]
    assert len(r_all) >= 29
    assert 0 < len(r_ca) < len(r_all)
    assert len(r_all_mode) <= len(r_ca)


def test_compare_withheld_country_has_no_diff():
    # США по литию в 2025 имеет статус withheld (mining)
    data = client.get("/api/compare?a=USA&b=AUS&mineral=li&lang=ru").json()
    mining_rows = [r for r in data["rows"] if r["stage"] == "mining"]
    assert mining_rows
    assert mining_rows[0]["a"]["status"] == "withheld"
    assert mining_rows[0]["diff_share_pct"] is None


def test_xlsx_endpoint():
    r = client.get("/api/export.xlsx?page=compare&a=CHN&b=COD&mineral=co&lang=ru")
    assert r.status_code == 200
    assert "spreadsheetml" in r.headers["content-type"]


def test_qa_defects_fixed():
    # D-01 & D-03: Helium leader is USA, Potash leader is CAN (no fake CHN 70%)
    mins = {m["id"]: m for m in client.get("/api/minerals?lang=ru").json()["minerals"]}
    assert mins["he"]["top_country"]["iso3"] == "USA"
    assert mins["k"]["top_country"]["iso3"] == "CAN"

    # D-02: Compare A=B=CHN redirects/falls back to different second country
    cmp_html = client.get("/ru/compare?a=CHN&b=CHN").text
    assert "COD" in cmp_html

    # D-21 & Logo: h1 and logo.svg present on home page
    home_html = client.get("/ru/").text
    assert "<h1" in home_html
    assert "/static/img/logo.svg" in home_html
    assert 'translate="no"' in home_html


def test_new_analytics_features():
    # Region profiles (Central Asia & EU)
    r_ca = client.get("/ru/region/CA")
    r_eu = client.get("/ru/region/EU")
    assert r_ca.status_code == 200 and "UZB" in r_ca.text
    assert r_eu.status_code == 200 and "DEU" in r_eu.text

    # Mineral HHI, historical trend & buyer dependency simulator
    li_prof = client.get("/api/minerals/lithium?lang=ru").json()
    assert li_prof["mineral"]["hhi_mining"] is not None
    assert len(li_prof["history"]) >= 10
    assert len(li_prof["buyer_dependencies"]) >= 1

    # Trade form filter
    co_ore = client.get("/api/trade?mineral=co&stage_form=ore").json()["flows"]
    assert all(f["stage_form"] == "ore" for f in co_ore)

    # Smart search intent
    s_ca = client.get("/api/search?q=центральная азия&lang=ru").json()["results"]
    assert s_ca and s_ca[0]["type"] == "region" and s_ca[0]["id"] == "CA"


def test_admin_auth_and_overview():
    r_unauth = client.get("/api/admin/overview")
    assert r_unauth.status_code == 401

    r_login = client.post("/api/admin/login", json={"username": "admin", "password": "kvm-admin-change-me", "totp": "000000"})
    assert r_login.status_code == 200

    r_ok = client.get("/api/admin/overview")
    assert r_ok.status_code == 200
    assert "conversion_factors" in r_ok.json()
