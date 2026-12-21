import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "masar.db"


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cities (
                id TEXT PRIMARY KEY,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                country_code TEXT NOT NULL,
                country_ar TEXT NOT NULL,
                country_en TEXT NOT NULL,
                currency TEXT NOT NULL,
                is_popular INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS operators (
                id TEXT PRIMARY KEY,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                mode TEXT NOT NULL CHECK (mode IN ('bus', 'train', 'flight')),
                country_code TEXT NOT NULL,
                rating REAL NOT NULL DEFAULT 4.2,
                reviews_count INTEGER NOT NULL DEFAULT 100,
                logo_color TEXT NOT NULL DEFAULT '#0077FF',
                logo_initials TEXT NOT NULL,
                website_url TEXT NOT NULL,
                cpc_rate_usd REAL NOT NULL DEFAULT 0.08,
                affiliate_pct REAL NOT NULL DEFAULT 5.0
            );

            CREATE TABLE IF NOT EXISTS trips (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operator_id TEXT NOT NULL REFERENCES operators(id) ON DELETE CASCADE,
                origin_city_id TEXT NOT NULL REFERENCES cities(id),
                dest_city_id TEXT NOT NULL REFERENCES cities(id),
                mode TEXT NOT NULL CHECK (mode IN ('bus', 'train', 'flight')),
                departure_time TEXT NOT NULL,
                arrival_time TEXT NOT NULL,
                duration_mins INTEGER NOT NULL,
                price REAL NOT NULL,
                currency TEXT NOT NULL,
                seat_class_ar TEXT NOT NULL,
                seat_class_en TEXT NOT NULL,
                boarding_point_ar TEXT NOT NULL,
                boarding_point_en TEXT NOT NULL,
                dropoff_point_ar TEXT NOT NULL,
                dropoff_point_en TEXT NOT NULL,
                amenities_json TEXT NOT NULL DEFAULT '[]',
                seats_available INTEGER NOT NULL DEFAULT 25,
                is_sponsored INTEGER NOT NULL DEFAULT 0,
                cancellation_ar TEXT NOT NULL DEFAULT 'حسب سياسة الشركة الناقلة',
                cancellation_en TEXT NOT NULL DEFAULT 'Per operator policy',
                data_source TEXT NOT NULL DEFAULT 'demo',
                external_id TEXT,
                booking_url TEXT,
                last_synced_at TEXT
            );

            CREATE TABLE IF NOT EXISTS outbound_clicks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trip_id INTEGER REFERENCES trips(id) ON DELETE SET NULL,
                operator_id TEXT NOT NULL REFERENCES operators(id) ON DELETE CASCADE,
                origin_city_id TEXT NOT NULL REFERENCES cities(id),
                dest_city_id TEXT NOT NULL REFERENCES cities(id),
                travel_date TEXT NOT NULL,
                passengers_count INTEGER NOT NULL DEFAULT 1,
                quoted_price REAL NOT NULL,
                currency TEXT NOT NULL,
                est_cpc_usd REAL NOT NULL DEFAULT 0.08,
                est_affiliate_value REAL NOT NULL DEFAULT 0,
                target_url TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS price_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                origin_city_id TEXT NOT NULL REFERENCES cities(id),
                dest_city_id TEXT NOT NULL REFERENCES cities(id),
                max_price REAL,
                contact TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_trips_route ON trips(origin_city_id, dest_city_id);
            CREATE INDEX IF NOT EXISTS idx_clicks_operator ON outbound_clicks(operator_id);
            CREATE INDEX IF NOT EXISTS idx_clicks_created ON outbound_clicks(created_at);
            """
        )
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    if "amenities_json" in d:
        try:
            d["amenities"] = json.loads(d.pop("amenities_json"))
        except Exception:
            d["amenities"] = []
    return d
