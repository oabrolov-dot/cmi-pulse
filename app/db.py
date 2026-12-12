import sqlite3
from contextlib import contextmanager
from typing import Iterator
from app.config import DB_PATH


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
-- Справочник стран (ISO 3166-1 alpha-3)
CREATE TABLE IF NOT EXISTS countries (
    iso3 TEXT PRIMARY KEY,
    iso2 TEXT NOT NULL,
    name_en TEXT NOT NULL,
    name_ru TEXT NOT NULL,
    name_uz TEXT NOT NULL,
    region TEXT DEFAULT '',
    is_ca INTEGER DEFAULT 0,
    lat REAL DEFAULT 0,
    lon REAL DEFAULT 0,
    translation_status_ru TEXT DEFAULT 'reviewed',
    translation_status_uz TEXT DEFAULT 'reviewed'
);

-- Справочник минералов
CREATE TABLE IF NOT EXISTS minerals (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    symbol TEXT NOT NULL,
    name_en TEXT NOT NULL,
    name_ru TEXT NOT NULL,
    name_uz TEXT NOT NULL,
    category TEXT NOT NULL, -- battery, ree, base, tech, pgm, alloy
    base_unit TEXT NOT NULL DEFAULT 't', -- t, t REO, kg
    alt_unit TEXT DEFAULT '', -- LCE и др.
    uses_en TEXT DEFAULT '',
    uses_ru TEXT DEFAULT '',
    uses_uz TEXT DEFAULT '',
    description_en TEXT DEFAULT '',
    description_ru TEXT DEFAULT '',
    description_uz TEXT DEFAULT '',
    risk_note_en TEXT DEFAULT '',
    risk_note_ru TEXT DEFAULT '',
    risk_note_uz TEXT DEFAULT '',
    translation_status_ru TEXT DEFAULT 'reviewed',
    translation_status_uz TEXT DEFAULT 'reviewed'
);

-- Перечни КВМ (раздел 3 ТЗ)
CREATE TABLE IF NOT EXISTS critical_list (
    id TEXT PRIMARY KEY,
    issuer TEXT NOT NULL CHECK(issuer IN ('us', 'eu', 'iea', 'ca')),
    country_iso3 TEXT DEFAULT '',
    title_en TEXT NOT NULL,
    title_ru TEXT DEFAULT '',
    title_uz TEXT DEFAULT '',
    version_year INTEGER NOT NULL,
    source_url TEXT DEFAULT '',
    published_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS critical_list_item (
    list_id TEXT NOT NULL REFERENCES critical_list(id) ON DELETE CASCADE,
    mineral_id TEXT NOT NULL REFERENCES minerals(id) ON DELETE CASCADE,
    category TEXT NOT NULL DEFAULT 'critical' CHECK(category IN ('critical', 'strategic')),
    note TEXT DEFAULT '',
    PRIMARY KEY (list_id, mineral_id)
);

-- Расширенная аналитика минералов: EU RMIS (EOL-RIR, заменимость, 65%), IEA 2030/2040, FEOC
CREATE TABLE IF NOT EXISTS mineral_analytics (
    mineral_id TEXT PRIMARY KEY REFERENCES minerals(id) ON DELETE CASCADE,
    eol_rir_pct REAL,
    companionality_pct REAL,
    substitutability TEXT DEFAULT '',
    dissipation_note TEXT DEFAULT '',
    eu_crma_stage TEXT DEFAULT '',
    eu_crma_top_iso3 TEXT DEFAULT '',
    eu_crma_max_share_pct REAL,
    clean_energy_pct REAL,
    demand_growth_2040 REAL,
    demand_outlook TEXT DEFAULT '',
    end_uses_json TEXT DEFAULT '[]',
    iea_scenarios_json TEXT DEFAULT '{}',
    us_feoc_exposed INTEGER DEFAULT 0,
    sources_json TEXT DEFAULT '{}',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Сопоставление кодов HS (6 знаков) с минералами (раздел 2 ТЗ)
CREATE TABLE IF NOT EXISTS hs_mapping (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mineral_id TEXT NOT NULL REFERENCES minerals(id) ON DELETE CASCADE,
    hs_code TEXT NOT NULL,
    stage_form TEXT NOT NULL CHECK(stage_form IN ('ore', 'concentrate', 'chemical', 'metal')),
    tier TEXT DEFAULT 'intermediate',
    confidence TEXT DEFAULT 'exact',
    caveat TEXT DEFAULT '',
    mfn_tariff_pct REAL,
    description_en TEXT DEFAULT '',
    grade_default REAL,
    stoich_factor REAL DEFAULT 1.0,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Справочник коэффициентов конвертации (раздел 5 ТЗ)
CREATE TABLE IF NOT EXISTS conversion_factors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_unit TEXT NOT NULL,
    to_unit TEXT NOT NULL,
    factor REAL NOT NULL,
    comment_en TEXT DEFAULT '',
    comment_ru TEXT DEFAULT '',
    comment_uz TEXT DEFAULT '',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(from_unit, to_unit)
);

-- Месторождения и рудники
CREATE TABLE IF NOT EXISTS deposits (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    country_iso3 TEXT NOT NULL REFERENCES countries(iso3),
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    minerals_json TEXT NOT NULL, -- JSON array of mineral_ids
    status TEXT NOT NULL CHECK(status IN ('production', 'development', 'exploration')),
    operator TEXT DEFAULT '',
    capacity REAL,
    unit TEXT DEFAULT 't/yr',
    source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Перерабатывающие заводы
CREATE TABLE IF NOT EXISTS facilities (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK(type IN ('refinery', 'smelter', 'cathode plant', 'separation')),
    country_iso3 TEXT NOT NULL REFERENCES countries(iso3),
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    minerals_json TEXT NOT NULL,
    capacity REAL,
    unit TEXT DEFAULT 't/yr',
    source TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Нормализованные показатели по 4 этапам (reserves, resources, mining, processing)
CREATE TABLE IF NOT EXISTS stage_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mineral_id TEXT NOT NULL REFERENCES minerals(id),
    country_iso3 TEXT NOT NULL REFERENCES countries(iso3),
    stage TEXT NOT NULL CHECK(stage IN ('reserves', 'resources', 'mining', 'processing')),
    year INTEGER NOT NULL,
    value REAL, -- NULL когда status in ('withheld', 'na', 'below', 'unconverted')
    unit TEXT NOT NULL,
    share_pct REAL, -- доля в мире, %
    yoy_pct REAL, -- изменение к прошлому году, %
    status TEXT NOT NULL DEFAULT 'ok' CHECK(status IN ('ok', 'withheld', 'na', 'zero', 'estimated', 'below', 'unconverted')),
    threshold_value REAL, -- для status='below' (< X)
    original_value TEXT DEFAULT '',
    original_unit TEXT DEFAULT '',
    source TEXT NOT NULL,
    source_year INTEGER NOT NULL,
    world_total REAL,
    world_note TEXT DEFAULT '',
    snapshot_version TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(mineral_id, country_iso3, stage, year)
);

-- Торговые потоки (этап 4: trade)
CREATE TABLE IF NOT EXISTS trade_flows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mineral_id TEXT NOT NULL REFERENCES minerals(id),
    hs_code TEXT NOT NULL,
    stage_form TEXT NOT NULL DEFAULT 'metal',
    reporter_iso3 TEXT NOT NULL REFERENCES countries(iso3),
    partner_iso3 TEXT NOT NULL REFERENCES countries(iso3),
    flow TEXT NOT NULL CHECK(flow IN ('export', 'import')),
    year INTEGER NOT NULL,
    value_usd REAL,
    net_weight_t REAL,
    element_weight_t REAL,
    status_usd TEXT NOT NULL DEFAULT 'ok',
    status_weight TEXT NOT NULL DEFAULT 'ok',
    source TEXT NOT NULL DEFAULT 'UN Comtrade',
    updated_at TEXT NOT NULL,
    UNIQUE(mineral_id, reporter_iso3, partner_iso3, hs_code, year, flow)
);

-- Исторические % доли по годам (CMA / USGS, только для временных графиков)
CREATE TABLE IF NOT EXISTS historical_shares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mineral_id TEXT NOT NULL REFERENCES minerals(id) ON DELETE CASCADE,
    country_iso3 TEXT NOT NULL REFERENCES countries(iso3) ON DELETE CASCADE,
    stage TEXT NOT NULL CHECK(stage IN ('reserves', 'mining')),
    year INTEGER NOT NULL,
    share_pct REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'CMA Historical / USGS',
    UNIQUE(mineral_id, country_iso3, stage, year)
);

-- Цены
CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mineral_id TEXT NOT NULL REFERENCES minerals(id),
    date TEXT NOT NULL,
    value REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    unit TEXT NOT NULL DEFAULT 'USD/t',
    source TEXT NOT NULL,
    UNIQUE(mineral_id, date)
);

-- Торговые ограничения и тарифы (WTO / OECD)
CREATE TABLE IF NOT EXISTS restrictions (
    id TEXT PRIMARY KEY,
    country_iso3 TEXT NOT NULL REFERENCES countries(iso3),
    mineral_id TEXT REFERENCES minerals(id),
    type TEXT NOT NULL CHECK(type IN ('ban', 'quota', 'licence', 'tax', 'tariff')),
    start_date TEXT NOT NULL,
    end_date TEXT DEFAULT '',
    description_en TEXT NOT NULL,
    description_ru TEXT DEFAULT '',
    description_uz TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    source TEXT NOT NULL DEFAULT 'WTO / OECD'
);

-- Туры (Guided Tours)
CREATE TABLE IF NOT EXISTS tours (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    title_en TEXT NOT NULL,
    title_ru TEXT NOT NULL,
    title_uz TEXT NOT NULL,
    category TEXT NOT NULL,
    stops_json TEXT NOT NULL
);

-- Сценарии (Scenario Presets)
CREATE TABLE IF NOT EXISTS scenarios (
    id TEXT PRIMARY KEY,
    title_en TEXT NOT NULL,
    title_ru TEXT NOT NULL,
    title_uz TEXT NOT NULL,
    description_en TEXT NOT NULL,
    description_ru TEXT NOT NULL,
    description_uz TEXT NOT NULL,
    icon TEXT DEFAULT 'alert-triangle',
    layers_json TEXT NOT NULL,
    mineral_id TEXT DEFAULT '',
    stage TEXT DEFAULT 'mining',
    bbox_json TEXT NOT NULL -- [lon, lat, zoom]
);

-- Пульс недели (Briefing)
CREATE TABLE IF NOT EXISTS pulse_items (
    id TEXT PRIMARY KEY,
    published_at TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('price', 'restriction', 'news')),
    mineral_id TEXT DEFAULT '',
    country_iso3 TEXT DEFAULT '',
    title_en TEXT NOT NULL,
    title_ru TEXT NOT NULL,
    title_uz TEXT NOT NULL,
    summary_en TEXT NOT NULL,
    summary_ru TEXT NOT NULL,
    summary_uz TEXT NOT NULL,
    delta_pct REAL,
    source TEXT NOT NULL
);

-- Синонимы для гибридного поиска (раздел 7 ТЗ)
CREATE TABLE IF NOT EXISTS synonyms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    term TEXT NOT NULL,
    target_type TEXT NOT NULL CHECK(target_type IN ('country', 'mineral')),
    target_id TEXT NOT NULL,
    lang TEXT DEFAULT 'all'
);

-- Лог пустых поисковых запросов
CREATE TABLE IF NOT EXISTS search_misses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    lang TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Raw-слой ETL (раздел 2 ТЗ — хранится бессрочно)
CREATE TABLE IF NOT EXISTS etl_raw (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector TEXT NOT NULL,
    source_version TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

-- Журнал запусков ETL
CREATE TABLE IF NOT EXISTS etl_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('success', 'error', 'skipped')),
    records_processed INTEGER DEFAULT 0,
    pending_reviews INTEGER DEFAULT 0,
    error_message TEXT DEFAULT '',
    snapshot_version TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL
);

-- Очередь ручной проверки скачков > 50% (раздел 2 ТЗ)
CREATE TABLE IF NOT EXISTS pending_validations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mineral_id TEXT NOT NULL,
    country_iso3 TEXT NOT NULL,
    stage TEXT NOT NULL,
    year INTEGER NOT NULL,
    prev_value REAL,
    new_value REAL,
    yoy_pct REAL,
    source TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'rejected')),
    payload_json TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Журнал изменений CMS (коэффициенты, перечни, переводы)
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    details_json TEXT DEFAULT '{}',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Сообщения об ошибках в данных (FEAT-10)
CREATE TABLE IF NOT EXISTS data_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_url TEXT NOT NULL,
    mineral_id TEXT DEFAULT '',
    country_iso3 TEXT DEFAULT '',
    stage TEXT DEFAULT '',
    year INTEGER,
    data_version TEXT DEFAULT '',
    description TEXT NOT NULL,
    suggested_value TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    reporter_email TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_stage_stats_lookup ON stage_stats(mineral_id, stage, year);
CREATE INDEX IF NOT EXISTS idx_stage_stats_country ON stage_stats(country_iso3, stage, year);
CREATE INDEX IF NOT EXISTS idx_trade_mineral_year ON trade_flows(mineral_id, year);
CREATE INDEX IF NOT EXISTS idx_trade_reporter ON trade_flows(reporter_iso3, partner_iso3, year);
"""


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(SCHEMA_SQL)
        # Safe additive migrations for existing DBs
        for tbl, col, typedef in [
            ("hs_mapping", "tier", "TEXT DEFAULT 'intermediate'"),
            ("hs_mapping", "confidence", "TEXT DEFAULT 'exact'"),
            ("hs_mapping", "caveat", "TEXT DEFAULT ''"),
            ("hs_mapping", "mfn_tariff_pct", "REAL"),
            ("restrictions", "hs_code", "TEXT DEFAULT ''"),
            ("restrictions", "rate_note", "TEXT DEFAULT ''"),
            ("restrictions", "legislation", "TEXT DEFAULT ''"),
            ("restrictions", "year", "INTEGER DEFAULT 2024"),
        ]:
            existing_cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {typedef}")
        # BUG-01: Remove any historical duplicate trade_flows rows and enforce unique index
        conn.execute(
            """
            DELETE FROM trade_flows
            WHERE id NOT IN (
                SELECT MIN(id) FROM trade_flows
                GROUP BY mineral_id, reporter_iso3, partner_iso3, hs_code, year, flow
            )
            """
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_trade_flows_unique
            ON trade_flows(mineral_id, reporter_iso3, partner_iso3, hs_code, year, flow)
            """
        )
