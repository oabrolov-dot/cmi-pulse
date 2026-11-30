import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "kvm_pulse.db")))
XLSX_CACHE_DIR = Path(os.getenv("XLSX_CACHE_DIR", str(DATA_DIR / "xlsx_cache")))
RAW_ETL_DIR = Path(os.getenv("RAW_ETL_DIR", str(DATA_DIR / "raw_etl")))
XLSX_CACHE_DIR.mkdir(parents=True, exist_ok=True)
RAW_ETL_DIR.mkdir(parents=True, exist_ok=True)

UN_COMTRADE_API_KEY = os.getenv("UN_COMTRADE_API_KEY", "")
WTO_API_KEY = os.getenv("WTO_API_KEY", "")

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "kvm-admin-change-me")
ADMIN_TOTP_SECRET = os.getenv("ADMIN_TOTP_SECRET", "JBSWY3DPEHPK3PXP")
SESSION_SECRET = os.getenv("SESSION_SECRET", "dev-session-secret-change-in-prod")

ALERT_TELEGRAM_BOT_TOKEN = os.getenv("ALERT_TELEGRAM_BOT_TOKEN", "")
ALERT_TELEGRAM_CHAT_ID = os.getenv("ALERT_TELEGRAM_CHAT_ID", "")
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "")

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000"
    ).split(",")
    if o.strip()
]

API_RATE_LIMIT_PER_MIN = int(os.getenv("API_RATE_LIMIT_PER_MIN", "300"))
XLSX_RATE_LIMIT_PER_HOUR = int(os.getenv("XLSX_RATE_LIMIT_PER_HOUR", "30"))
XLSX_MAX_ROWS = 100_000
