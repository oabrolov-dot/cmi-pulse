"""
Запуск ETL-коннекторов с полной изоляцией ошибок:
падение одного коннектора не останавливает остальные.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.etl.connectors.usgs import USGSConnector
from app.etl.connectors.iea import IEAConnector
from app.etl.connectors.comtrade import ComtradeConnector
from app.etl.connectors.wto import WTOConnector
from app.etl.connectors.eu_rmis import EURMISConnector
from app.etl.real_ingest import ingest_all_real_datasets

CONNECTORS = {
    "usgs": USGSConnector,
    "iea": IEAConnector,
    "comtrade": ComtradeConnector,
    "wto": WTOConnector,
    "eu_rmis": EURMISConnector,
}


def run_etl(connector_names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    snapshot_version = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    real_counts = ingest_all_real_datasets()
    targets = connector_names or list(CONNECTORS.keys())
    results: List[Dict[str, Any]] = [{"connector": "open_datasets", "status": "ok", "counts": real_counts}]
    for name in targets:
        cls = CONNECTORS.get(name)
        if not cls:
            results.append({"connector": name, "status": "error", "error": f"Unknown connector {name}"})
            continue
        results.append(cls().run(snapshot_version))
    return results


if __name__ == "__main__":
    import sys
    names = sys.argv[1:] if len(sys.argv) > 1 else None
    print(run_etl(names))
