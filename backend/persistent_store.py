"""
Persistent storage abstraction for business-critical user/analytics data
(`outbound_clicks` and `price_alerts`).

- When DATABASE_URL is set (PostgreSQL — Neon, Supabase, or Render Postgres),
  data is stored permanently across deploys and restarts.
- When DATABASE_URL is not set, falls back cleanly to local SQLite.
"""
import os
from typing import Any, Dict, List, Optional

from backend.database import get_connection as get_sqlite_conn

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_POSTGRES = DATABASE_URL.startswith(("postgres://", "postgresql://"))

_pg_conn_url = DATABASE_URL
if _pg_conn_url.startswith("postgres://"):
    _pg_conn_url = "postgresql://" + _pg_conn_url[len("postgres://"):]


def _get_pg_conn():
    import psycopg
    from psycopg.rows import dict_row

    return psycopg.connect(_pg_conn_url, row_factory=dict_row, autocommit=True)


def storage_backend() -> str:
    return "postgres" if USE_POSTGRES else "sqlite"


def init_persistent_store() -> None:
    if not USE_POSTGRES:
        # SQLite tables are already initialized in backend.database.init_db()
        return

    with _get_pg_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS outbound_clicks (
                id BIGSERIAL PRIMARY KEY,
                trip_id INTEGER,
                operator_id TEXT NOT NULL,
                origin_city_id TEXT NOT NULL,
                dest_city_id TEXT NOT NULL,
                travel_date TEXT NOT NULL,
                passengers_count INTEGER NOT NULL DEFAULT 1,
                quoted_price DOUBLE PRECISION NOT NULL,
                currency TEXT NOT NULL,
                est_cpc_usd DOUBLE PRECISION NOT NULL DEFAULT 0.08,
                est_affiliate_value DOUBLE PRECISION NOT NULL DEFAULT 0,
                target_url TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS price_alerts (
                id BIGSERIAL PRIMARY KEY,
                origin_city_id TEXT NOT NULL,
                dest_city_id TEXT NOT NULL,
                max_price DOUBLE PRECISION,
                contact TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pg_clicks_operator ON outbound_clicks(operator_id);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pg_clicks_created ON outbound_clicks(created_at);")


def insert_outbound_click(
    *,
    trip_id: int,
    operator_id: str,
    origin_city_id: str,
    dest_city_id: str,
    travel_date: str,
    passengers_count: int,
    quoted_price: float,
    currency: str,
    est_cpc_usd: float,
    est_affiliate_value: float,
    target_url: str,
    created_at: str,
) -> int:
    if USE_POSTGRES:
        with _get_pg_conn() as conn:
            row = conn.execute(
                """
                INSERT INTO outbound_clicks (
                    trip_id, operator_id, origin_city_id, dest_city_id,
                    travel_date, passengers_count, quoted_price, currency,
                    est_cpc_usd, est_affiliate_value, target_url, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    trip_id, operator_id, origin_city_id, dest_city_id,
                    travel_date, passengers_count, quoted_price, currency,
                    est_cpc_usd, est_affiliate_value, target_url, created_at,
                ),
            ).fetchone()
            return int(row["id"])

    conn = get_sqlite_conn()
    try:
        cur = conn.execute(
            """
            INSERT INTO outbound_clicks (
                trip_id, operator_id, origin_city_id, dest_city_id,
                travel_date, passengers_count, quoted_price, currency,
                est_cpc_usd, est_affiliate_value, target_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trip_id, operator_id, origin_city_id, dest_city_id,
                travel_date, passengers_count, quoted_price, currency,
                est_cpc_usd, est_affiliate_value, target_url, created_at,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def insert_price_alert(
    *,
    origin_city_id: str,
    dest_city_id: str,
    max_price: Optional[float],
    contact: str,
    created_at: str,
) -> None:
    if USE_POSTGRES:
        with _get_pg_conn() as conn:
            conn.execute(
                """
                INSERT INTO price_alerts (origin_city_id, dest_city_id, max_price, contact, created_at)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (origin_city_id, dest_city_id, max_price, contact, created_at),
            )
        return

    conn = get_sqlite_conn()
    try:
        conn.execute(
            """
            INSERT INTO price_alerts (origin_city_id, dest_city_id, max_price, contact, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (origin_city_id, dest_city_id, max_price, contact, created_at),
        )
        conn.commit()
    finally:
        conn.close()


def get_counts() -> Dict[str, int]:
    if USE_POSTGRES:
        with _get_pg_conn() as conn:
            clicks = conn.execute("SELECT COUNT(*) AS cnt FROM outbound_clicks").fetchone()["cnt"]
            alerts = conn.execute("SELECT COUNT(*) AS cnt FROM price_alerts").fetchone()["cnt"]
            return {"clicks_count": int(clicks), "alerts_count": int(alerts)}

    conn = get_sqlite_conn()
    try:
        clicks = conn.execute("SELECT COUNT(*) FROM outbound_clicks").fetchone()[0]
        alerts = conn.execute("SELECT COUNT(*) FROM price_alerts").fetchone()[0]
        return {"clicks_count": int(clicks), "alerts_count": int(alerts)}
    finally:
        conn.close()


def get_analytics_payload() -> Dict[str, Any]:
    """
    Aggregates click referral analytics and joins operator/city metadata
    from the local catalog SQLite database.
    """
    if USE_POSTGRES:
        with _get_pg_conn() as pg:
            totals_row = pg.execute(
                """
                SELECT
                    COUNT(*) AS total_clicks,
                    COALESCE(SUM(est_cpc_usd), 0) AS total_cpc_usd,
                    COALESCE(SUM(est_affiliate_value), 0) AS total_affiliate_usd,
                    COALESCE(SUM(passengers_count), 0) AS total_passengers
                FROM outbound_clicks
                """
            ).fetchone()
            op_rows = pg.execute(
                """
                SELECT
                    operator_id,
                    COUNT(*) AS clicks,
                    COALESCE(SUM(passengers_count), 0) AS passengers,
                    COALESCE(SUM(est_cpc_usd), 0) AS est_cpc_usd,
                    COALESCE(SUM(est_affiliate_value), 0) AS est_affiliate_usd
                FROM outbound_clicks
                GROUP BY operator_id
                ORDER BY clicks DESC
                """
            ).fetchall()
            recent_rows = pg.execute(
                """
                SELECT * FROM outbound_clicks
                ORDER BY id DESC
                LIMIT 20
                """
            ).fetchall()
    else:
        sq = get_sqlite_conn()
        try:
            totals_row = dict(
                sq.execute(
                    """
                    SELECT
                        COUNT(*) AS total_clicks,
                        COALESCE(SUM(est_cpc_usd), 0) AS total_cpc_usd,
                        COALESCE(SUM(est_affiliate_value), 0) AS total_affiliate_usd,
                        COALESCE(SUM(passengers_count), 0) AS total_passengers
                    FROM outbound_clicks
                    """
                ).fetchone()
            )
            op_rows = [
                dict(r)
                for r in sq.execute(
                    """
                    SELECT
                        operator_id,
                        COUNT(*) AS clicks,
                        COALESCE(SUM(passengers_count), 0) AS passengers,
                        COALESCE(SUM(est_cpc_usd), 0) AS est_cpc_usd,
                        COALESCE(SUM(est_affiliate_value), 0) AS est_affiliate_usd
                    FROM outbound_clicks
                    GROUP BY operator_id
                    ORDER BY clicks DESC
                    """
                ).fetchall()
            ]
            recent_rows = [
                dict(r)
                for r in sq.execute(
                    """
                    SELECT * FROM outbound_clicks
                    ORDER BY id DESC
                    LIMIT 20
                    """
                ).fetchall()
            ]
        finally:
            sq.close()

    # Load operator and city metadata from local SQLite catalog
    sq = get_sqlite_conn()
    try:
        ops_map = {r["id"]: dict(r) for r in sq.execute("SELECT * FROM operators").fetchall()}
        cities_map = {r["id"]: dict(r) for r in sq.execute("SELECT * FROM cities").fetchall()}
    finally:
        sq.close()

    by_operator: List[Dict[str, Any]] = []
    for r in op_rows:
        op = ops_map.get(r["operator_id"])
        if not op:
            continue
        by_operator.append(
            {
                "id": op["id"],
                "name_ar": op["name_ar"],
                "name_en": op["name_en"],
                "mode": op["mode"],
                "country_code": op["country_code"],
                "logo_color": op["logo_color"],
                "logo_initials": op["logo_initials"],
                "website_url": op["website_url"],
                "cpc_rate_usd": op["cpc_rate_usd"],
                "affiliate_pct": op["affiliate_pct"],
                "clicks": int(r["clicks"]),
                "passengers": int(r["passengers"]),
                "est_cpc_usd": round(float(r["est_cpc_usd"]), 2),
                "est_affiliate_usd": round(float(r["est_affiliate_usd"]), 2),
            }
        )

    recent_clicks: List[Dict[str, Any]] = []
    for r in recent_rows:
        item = dict(r)
        op = ops_map.get(item["operator_id"], {})
        c1 = cities_map.get(item["origin_city_id"], {})
        c2 = cities_map.get(item["dest_city_id"], {})
        item["operator_ar"] = op.get("name_ar", item["operator_id"])
        item["operator_en"] = op.get("name_en", item["operator_id"])
        item["origin_ar"] = c1.get("name_ar", item["origin_city_id"])
        item["origin_en"] = c1.get("name_en", item["origin_city_id"])
        item["dest_ar"] = c2.get("name_ar", item["dest_city_id"])
        item["dest_en"] = c2.get("name_en", item["dest_city_id"])
        recent_clicks.append(item)

    return {
        "storage_backend": storage_backend(),
        "summary": {
            "total_clicks": int(totals_row["total_clicks"]),
            "total_passengers": int(totals_row["total_passengers"]),
            "total_cpc_usd": round(float(totals_row["total_cpc_usd"]), 2),
            "total_affiliate_usd": round(float(totals_row["total_affiliate_usd"]), 2),
        },
        "by_operator": by_operator,
        "recent_clicks": recent_clicks,
    }
