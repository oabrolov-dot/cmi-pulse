"""
UN Comtrade REST API Connector:
- Экспорт и импорт по кодам HS 6 знаков: стоимость в USD, вес нетто (kg -> t), партнёры
- Ключ API берётся только из UN_COMTRADE_API_KEY в переменных окружения сервера
- Частота: ежедневно
"""
from datetime import datetime, timezone
from typing import Any, Dict, List
import httpx

from app.config import UN_COMTRADE_API_KEY
from app.db import db_session
from app.etl.base import BaseConnector


class ComtradeConnector(BaseConnector):
    name = "comtrade"
    source_label = "UN Comtrade"
    API_URL = "https://comtradeapi.un.org/data/v1/get/C/A/HS"

    def fetch_raw(self) -> Dict[str, Any]:
        if not UN_COMTRADE_API_KEY:
            return {
                "source": "UN Comtrade",
                "version": "2024.annual",
                "api_key_configured": False,
                "records": [],
            }

        # Запрос для ключевых HS-кодов (пример: Li2CO3 283691, Co 810520)
        headers = {"Ocp-Apim-Subscription-Key": UN_COMTRADE_API_KEY}
        params = {"cmdCode": "283691,810520", "period": "2024", "flowCode": "X,M"}
        try:
            resp = httpx.get(self.API_URL, headers=headers, params=params, timeout=10.0)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "source": "UN Comtrade",
                    "version": "2024.live",
                    "api_key_configured": True,
                    "records": data.get("data", [])[:500],
                }
        except Exception:
            pass
        return {
            "source": "UN Comtrade",
            "version": "2024.fallback",
            "api_key_configured": True,
            "records": [],
        }

    def transform_and_load(self, raw_payload: Dict[str, Any], snapshot_version: str) -> Dict[str, int]:
        records: List[Dict[str, Any]] = raw_payload.get("records", [])
        if not records:
            return {"processed": 0, "pending_reviews": 0}

        now = datetime.now(timezone.utc).isoformat()
        processed = 0
        with db_session() as conn:
            # Загружаем маппинг HS -> mineral_id
            hs_rows = conn.execute("SELECT hs_code, mineral_id, stage_form, grade_default, stoich_factor FROM hs_mapping").fetchall()
            hs_map = {r["hs_code"]: dict(r) for r in hs_rows}

            for rec in records:
                cmd = str(rec.get("cmdCode", ""))
                if cmd not in hs_map:
                    continue
                m = hs_map[cmd]
                val_usd = rec.get("primaryValue")
                net_kg = rec.get("netWgt")
                net_t = round(float(net_kg) * 0.001, 4) if net_kg is not None else None
                elem_t = (
                    round(net_t * m["grade_default"] * m["stoich_factor"], 4)
                    if (net_t is not None and m["grade_default"] is not None)
                    else None
                )
                flow = "export" if rec.get("flowCode") == "X" else "import"
                reporter = rec.get("reporterISO")
                partner = rec.get("partnerISO")
                if not reporter or not partner:
                    continue
                # Проверяем наличие стран в справочнике
                has_rep = conn.execute("SELECT 1 FROM countries WHERE iso3=?", (reporter,)).fetchone()
                has_par = conn.execute("SELECT 1 FROM countries WHERE iso3=?", (partner,)).fetchone()
                if not has_rep or not has_par:
                    continue

                conn.execute(
                    """
                    INSERT OR REPLACE INTO trade_flows
                    (mineral_id, hs_code, stage_form, reporter_iso3, partner_iso3, flow, year,
                     value_usd, net_weight_t, element_weight_t, status_usd, status_weight, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'UN Comtrade', ?)
                    """,
                    (
                        m["mineral_id"], cmd, m["stage_form"], reporter, partner, flow,
                        int(rec.get("period", 2024)),
                        float(val_usd) if val_usd is not None else None,
                        net_t,
                        elem_t,
                        "ok" if val_usd is not None else "na",
                        "ok" if net_t is not None else "na",
                        now,
                    ),
                )
                processed += 1
        return {"processed": processed, "pending_reviews": 0}
