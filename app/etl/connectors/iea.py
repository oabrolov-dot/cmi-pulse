"""
IEA Connector (Critical Minerals Data Explorer & Global Critical Minerals Outlook):
- Переработка / рафинирование, доли стран, спрос
- Частота: еженедельно
"""
from datetime import datetime, timezone
from typing import Any, Dict, List
import httpx

from app.db import db_session
from app.etl.base import BaseConnector, validate_stage_batch
from app.etl.converter import compute_share_pct, parse_raw_value


class IEAConnector(BaseConnector):
    name = "iea"
    source_label = "IEA Global Critical Minerals Outlook"
    IEA_URL = "https://www.iea.org/data-and-statistics/data-tools/critical-minerals-data-explorer"

    def fetch_raw(self) -> Dict[str, Any]:
        live_checked = False
        try:
            resp = httpx.get(self.IEA_URL, timeout=6.0, follow_redirects=True)
            live_checked = resp.status_code == 200
        except Exception:
            live_checked = False

        return {
            "source": "IEA Critical Minerals Outlook 2025",
            "version": "2025.1",
            "live_checked": live_checked,
            "records": [],
        }

    def transform_and_load(self, raw_payload: Dict[str, Any], snapshot_version: str) -> Dict[str, int]:
        records: List[Dict[str, Any]] = raw_payload.get("records", [])
        if not records:
            return {"processed": 0, "pending_reviews": 0}

        now = datetime.now(timezone.utc).isoformat()
        normalized = []
        for rec in records:
            val, status, threshold = parse_raw_value(rec.get("raw_value"))
            world_total = rec.get("world_total")
            share = rec.get("share_pct")
            if share is None:
                share = compute_share_pct(val, world_total, status)
            normalized.append(
                {
                    "mineral_id": rec["mineral_id"],
                    "country_iso3": rec["country_iso3"],
                    "stage": "processing",
                    "year": int(rec["year"]),
                    "value": val,
                    "unit": rec.get("unit", "t"),
                    "share_pct": share,
                    "yoy_pct": None,
                    "status": status,
                    "threshold_value": threshold,
                    "original_value": str(rec.get("raw_value", "")),
                    "original_unit": rec.get("original_unit", rec.get("unit", "t")),
                    "source": "IEA",
                    "source_year": int(rec.get("source_year", 2025)),
                    "world_total": world_total,
                    "world_note": rec.get("world_note", ""),
                    "snapshot_version": snapshot_version,
                    "updated_at": now,
                }
            )

        accepted, pending_count = validate_stage_batch(normalized)
        with db_session() as conn:
            for r in accepted:
                conn.execute(
                    """
                    INSERT INTO stage_stats
                    (mineral_id, country_iso3, stage, year, value, unit, share_pct, yoy_pct, status,
                     threshold_value, original_value, original_unit, source, source_year, world_total, world_note, snapshot_version, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(mineral_id, country_iso3, stage, year) DO UPDATE SET
                        value=excluded.value, unit=excluded.unit, share_pct=excluded.share_pct,
                        status=excluded.status, source=excluded.source, source_year=excluded.source_year,
                        snapshot_version=excluded.snapshot_version, updated_at=excluded.updated_at
                    """,
                    (
                        r["mineral_id"], r["country_iso3"], r["stage"], r["year"],
                        r["value"], r["unit"], r["share_pct"], r["yoy_pct"], r["status"],
                        r["threshold_value"], r["original_value"], r["original_unit"],
                        r["source"], r["source_year"], r["world_total"], r["world_note"],
                        r["snapshot_version"], r["updated_at"],
                    ),
                )
        return {"processed": len(accepted), "pending_reviews": pending_count}
