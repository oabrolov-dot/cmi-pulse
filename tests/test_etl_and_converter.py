from app.etl.base import validate_stage_batch
from app.etl.converter import compute_share_pct, convert_to_element_mass, parse_raw_value
from app.etl.runner import CONNECTORS, run_etl
from app.etl.seed_data import seed_all


def test_parse_raw_values_and_statuses():
    assert parse_raw_value("W") == (None, "withheld", None)
    assert parse_raw_value("NA") == (None, "na", None)
    assert parse_raw_value("0") == (0.0, "zero", None)
    assert parse_raw_value("< 50") == (None, "below", 50.0)
    assert parse_raw_value("1200e") == (1200.0, "estimated", None)
    assert parse_raw_value("15 400") == (15400.0, "ok", None)


def test_conversion_and_shares():
    val, st = convert_to_element_mass(1000.0, grade=None)
    assert val is None and st == "unconverted"

    val2, st2 = convert_to_element_mass(1000.0, grade=0.06, k_stoich=0.4646)
    assert st2 == "ok" and abs(val2 - 27.876) < 0.01

    assert compute_share_pct(None, 1000.0, "withheld") is None
    assert compute_share_pct(250.0, 1000.0, "ok") == 25.0


def test_validate_stage_batch_caps_shares_and_flags_jumps():
    seed_all()
    rows = [
        {"mineral_id": "li", "country_iso3": "AUS", "stage": "mining", "year": 2026,
         "value": 500000.0, "unit": "t", "share_pct": 65.0, "status": "ok",
         "threshold_value": None, "original_value": "500000", "original_unit": "t",
         "source": "USGS", "source_year": 2026, "world_total": 700000, "world_note": "", "snapshot_version": "2026-11-25", "updated_at": "2026-11-25"},
        {"mineral_id": "li", "country_iso3": "CHL", "stage": "mining", "year": 2026,
         "value": 55000.0, "unit": "t", "share_pct": 50.0, "status": "ok",
         "threshold_value": None, "original_value": "55000", "original_unit": "t",
         "source": "USGS", "source_year": 2026, "world_total": 700000, "world_note": "", "snapshot_version": "2026-11-25", "updated_at": "2026-11-25"},
    ]
    accepted, pending = validate_stage_batch(rows)
    # AUS 92k -> 500k (>50% jump) должен попасть в pending
    assert pending >= 1
    # Сумма долей нормирована <= 100%
    assert sum(r["share_pct"] for r in accepted) <= 100.0


def test_etl_isolation_when_one_connector_fails(monkeypatch):
    class BrokenConnector:
        def run(self, snapshot_version):
            return {"connector": "broken", "status": "error", "error": "Simulated failure"}

    monkeypatch.setitem(CONNECTORS, "wto", BrokenConnector)
    results = run_etl(["usgs", "wto", "iea"])
    statuses = {r["connector"] if "connector" in r else "wto": r["status"] for r in results}
    assert statuses["usgs"] == "success"
    assert statuses["iea"] == "success"
