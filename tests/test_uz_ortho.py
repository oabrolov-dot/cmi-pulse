import json
from pathlib import Path
from app.db import db_session
from app.etl.seed_data import seed_all
from app.i18n.uz_ortho import normalize_uz_for_search, to_uz_2026, validate_uz_2026


def test_uz_converter_rules():
    assert to_uz_2026("Oʻzbekiston") == "Özbekiston"
    assert to_uz_2026("G'allaorol") == "Ğallaorol"
    assert to_uz_2026("Shahar va Chorsu") == "Şahar va Çorsu"
    assert to_uz_2026("ma'no va san`at") == "ma\u02BCno va san\u02BCat"


def test_uz_json_and_db_have_no_legacy_orthography():
    seed_all()
    uz_json = json.loads(Path("app/i18n/uz.json").read_text(encoding="utf-8"))
    for k, v in uz_json.items():
        errs = validate_uz_2026(v)
        assert not errs, f"uz.json[{k}]={v} failed: {errs}"

    with db_session() as conn:
        for table, col in [("countries", "name_uz"), ("minerals", "name_uz"), ("pulse_items", "title_uz")]:
            rows = conn.execute(f"SELECT {col} FROM {table}").fetchall()
            for r in rows:
                errs = validate_uz_2026(r[0])
                assert not errs, f"{table}.{col}={r[0]} failed: {errs}"


def test_uz_search_normalization_matches_both_orthographies():
    assert normalize_uz_for_search("Oʻzbekiston") == normalize_uz_for_search("Özbekiston")
    assert normalize_uz_for_search("O'zbekiston") == normalize_uz_for_search("Özbekiston")
    assert normalize_uz_for_search("Shahar") == normalize_uz_for_search("Şahar")
