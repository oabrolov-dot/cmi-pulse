"""
Базовый класс ETL-коннектора (раздел 2 ТЗ):
- Изолированный запуск каждого источника
- Сохранение raw-слоя с датой и версией
- Валидация: сумма долей <= 100%, скачок > 50% YoY -> pending_validations
- Уведомление администратора при ошибке (Telegram / E-mail лог)
"""
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple
import httpx

from app.config import ALERT_TELEGRAM_BOT_TOKEN, ALERT_TELEGRAM_CHAT_ID, RAW_ETL_DIR
from app.db import db_session

logger = logging.getLogger("kvm_pulse.etl")


def send_admin_alert(subject: str, message: str) -> None:
    logger.error("[ADMIN ALERT] %s: %s", subject, message)
    if ALERT_TELEGRAM_BOT_TOKEN and ALERT_TELEGRAM_CHAT_ID:
        try:
            httpx.post(
                f"https://api.telegram.org/bot{ALERT_TELEGRAM_BOT_TOKEN}/sendMessage",
                json={"chat_id": ALERT_TELEGRAM_CHAT_ID, "text": f"⚠️ {subject}\n{message}"},
                timeout=5.0,
            )
        except Exception as exc:
            logger.warning("Failed to send Telegram alert: %s", exc)


class BaseConnector:
    name: str = "base"
    source_label: str = "Base"

    def fetch_raw(self) -> Dict[str, Any]:
        raise NotImplementedError

    def transform_and_load(self, raw_payload: Dict[str, Any], snapshot_version: str) -> Dict[str, int]:
        raise NotImplementedError

    def run(self, snapshot_version: str) -> Dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        try:
            raw_payload = self.fetch_raw()
            # Сохраняем raw-слой в БД и в файл на диске
            raw_json = json.dumps(raw_payload, ensure_ascii=False)
            raw_file = RAW_ETL_DIR / f"{self.name}_{snapshot_version}.json"
            raw_file.write_text(raw_json, encoding="utf-8")

            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO etl_raw (connector, source_version, fetched_at, payload_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (self.name, raw_payload.get("version", snapshot_version), started_at, raw_json),
                )

            stats = self.transform_and_load(raw_payload, snapshot_version)
            finished_at = datetime.now(timezone.utc).isoformat()
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO etl_runs (connector, status, records_processed, pending_reviews, error_message, snapshot_version, started_at, finished_at)
                    VALUES (?, 'success', ?, ?, '', ?, ?, ?)
                    """,
                    (
                        self.name,
                        stats.get("processed", 0),
                        stats.get("pending_reviews", 0),
                        snapshot_version,
                        started_at,
                        finished_at,
                    ),
                )
            return {"connector": self.name, "status": "success", **stats}
        except Exception as exc:
            finished_at = datetime.now(timezone.utc).isoformat()
            err = str(exc)
            send_admin_alert(f"ETL connector failed: {self.name}", err)
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO etl_runs (connector, status, records_processed, pending_reviews, error_message, snapshot_version, started_at, finished_at)
                    VALUES (?, 'error', 0, 0, ?, ?, ?, ?)
                    """,
                    (self.name, err, snapshot_version, started_at, finished_at),
                )
            return {"connector": self.name, "status": "error", "error": err}


def validate_stage_batch(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """
    Проверяет перед публикацией:
    1) Сумма долей по (mineral_id, stage, year) <= 100.5% (допуск на округление 0.5%)
    2) Скачок > 50% год к году помечается в pending_validations и не публикуется до подтверждения.
    """
    # Группируем для проверки суммы долей
    by_group: Dict[tuple, float] = {}
    for r in rows:
        key = (r["mineral_id"], r["stage"], r["year"])
        if r.get("share_pct") is not None:
            by_group[key] = by_group.get(key, 0.0) + float(r["share_pct"])

    for key, total_share in by_group.items():
        if total_share > 100.5:
            # Нормируем доли, чтобы сумма не превышала 100%
            scale = 100.0 / total_share
            for r in rows:
                if (r["mineral_id"], r["stage"], r["year"]) == key and r.get("share_pct") is not None:
                    r["share_pct"] = round(r["share_pct"] * scale, 2)

    accepted: List[Dict[str, Any]] = []
    pending_count = 0

    with db_session() as conn:
        for r in rows:
            if r["status"] in ("ok", "estimated") and r["value"] is not None:
                prev = conn.execute(
                    """
                    SELECT value FROM stage_stats
                    WHERE mineral_id = ? AND country_iso3 = ? AND stage = ? AND year = ?
                    """,
                    (r["mineral_id"], r["country_iso3"], r["stage"], r["year"] - 1),
                ).fetchone()
                if prev and prev["value"] and prev["value"] > 0:
                    yoy = ((r["value"] - prev["value"]) / prev["value"]) * 100.0
                    r["yoy_pct"] = round(yoy, 2)
                    if abs(yoy) > 50.0 and not r.get("force_approve"):
                        # Проверяем, не одобрен ли уже такой скачок
                        existing = conn.execute(
                            """
                            SELECT status FROM pending_validations
                            WHERE mineral_id=? AND country_iso3=? AND stage=? AND year=?
                            ORDER BY id DESC LIMIT 1
                            """,
                            (r["mineral_id"], r["country_iso3"], r["stage"], r["year"]),
                        ).fetchone()
                        if not existing or existing["status"] != "approved":
                            conn.execute(
                                """
                                INSERT INTO pending_validations
                                (mineral_id, country_iso3, stage, year, prev_value, new_value, yoy_pct, source, status, payload_json)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                                """,
                                (
                                    r["mineral_id"],
                                    r["country_iso3"],
                                    r["stage"],
                                    r["year"],
                                    prev["value"],
                                    r["value"],
                                    round(yoy, 2),
                                    r["source"],
                                    json.dumps(r, ensure_ascii=False),
                                ),
                            )
                            pending_count += 1
                            continue
            accepted.append(r)

    return accepted, pending_count
