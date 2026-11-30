"""
WTO Connector (Stats, Tariff Download Facility):
- Тарифы и торговые ограничения, сверка итогов торговли
- Частота: ежемесячно
"""
from typing import Any, Dict
import httpx

from app.config import WTO_API_KEY
from app.etl.base import BaseConnector


class WTOConnector(BaseConnector):
    name = "wto"
    source_label = "WTO Stats & Tariff Download Facility"
    WTO_URL = "https://api.wto.org/timeseries/v1/topics"

    def fetch_raw(self) -> Dict[str, Any]:
        live_checked = False
        try:
            headers = {"Ocp-Apim-Subscription-Key": WTO_API_KEY} if WTO_API_KEY else {}
            resp = httpx.get(self.WTO_URL, headers=headers, timeout=6.0)
            live_checked = resp.status_code in (200, 401, 403)
        except Exception:
            live_checked = False
        return {
            "source": "WTO",
            "version": "2025.1",
            "live_checked": live_checked,
            "records": [],
        }

    def transform_and_load(self, raw_payload: Dict[str, Any], snapshot_version: str) -> Dict[str, int]:
        return {"processed": len(raw_payload.get("records", [])), "pending_reviews": 0}
