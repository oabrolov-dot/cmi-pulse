from app.etl.seed_data import seed_all
from app.services.search import hybrid_search


def test_search_country_priority_multilang():
    seed_all()
    for q in ("Китай", "China", "Xitoy", "CHN"):
        res = hybrid_search(q, lang="ru")
        assert res["results"], f"No results for {q}"
        assert res["results"][0]["type"] == "country"
        assert res["results"][0]["id"] == "CHN"


def test_search_combo_country_plus_mineral():
    seed_all()
    res = hybrid_search("Китай литий", lang="ru")
    combos = [r for r in res["results"] if r["type"] == "combo"]
    assert combos, "Expected combo result for 'Китай литий'"
    assert combos[0]["country_iso3"] == "CHN"
    assert combos[0]["mineral_id"] == "li"


def test_search_uzbek_orthographies_and_typos():
    seed_all()
    r1 = hybrid_search("Oʻzbekiston", lang="uz")
    r2 = hybrid_search("Özbekiston", lang="uz")
    assert r1["results"][0]["id"] == "UZB"
    assert r2["results"][0]["id"] == "UZB"

    # Опечатка
    r_typo = hybrid_search("Kobaldt", lang="ru")
    assert any(x["id"] == "co" for x in r_typo["results"])
