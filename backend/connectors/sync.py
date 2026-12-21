"""
Orchestrates live scraping connectors and upserts real trips into SQLite.
"""
import datetime
from typing import Dict, List

from backend.connectors.abela import get_abela_trips
from backend.connectors.bluebus import fetch_bluebus_live, fetch_superjet_distribusion_live
from backend.connectors.enr_official import get_enr_official_trips
from backend.connectors.gobus import fetch_gobus_live
from backend.connectors.laravel_bus import fetch_highbus_live, fetch_superjet_live
from backend.connectors.travelpayouts import ensure_flight_operators, fetch_travelpayouts_flights_live
from backend.database import get_connection
from backend.seed import CITIES, OPERATORS


def sync_egypt_live(travel_date: str | None = None) -> Dict:
    target_date = travel_date or (datetime.date.today() + datetime.timedelta(days=1)).isoformat()

    live_trips: List[Dict] = []
    report: Dict[str, int] = {}
    diagnostics: Dict = {}

    for name, fn in [
        ("gobus", fetch_gobus_live),
        ("bluebus", fetch_bluebus_live),
    ]:
        try:
            items = fn(target_date)
            live_trips.extend(items)
            report[name] = len(items)
        except Exception as exc:
            report[name] = 0
            diagnostics[name] = {"errors": [f"{type(exc).__name__}: {exc}"]}

    for name, fn in [
        ("superjet", fetch_superjet_live),
        ("highjet", fetch_highbus_live),
    ]:
        try:
            items = fn(target_date, diagnostics=diagnostics)
            if name == "superjet" and len(items) == 0:
                # Non-Egyptian servers (like Render US) get geo-redirected to Super Jet's Distribusion portal
                fb_items = fetch_superjet_distribusion_live(target_date)
                items = fb_items
                diagnostics.setdefault("superjet", {})["fallback"] = f"distribusion:{len(fb_items)}"
            live_trips.extend(items)
            report[name] = len(items)
        except Exception as exc:
            report[name] = 0
            diagnostics[name] = {"errors": [f"{type(exc).__name__}: {exc}"]}

    try:
        enr_trips = get_enr_official_trips()
        live_trips.extend(enr_trips)
        report["enr_trains"] = len(enr_trips)
    except Exception:
        report["enr_trains"] = 0

    try:
        abela_trips = get_abela_trips()
        live_trips.extend(abela_trips)
        report["abela_sleeper"] = len(abela_trips)
    except Exception:
        report["abela_sleeper"] = 0

    try:
        tp_flights = fetch_travelpayouts_flights_live()
        live_trips.extend(tp_flights)
        report["travelpayouts_flights"] = len(tp_flights)
    except Exception:
        report["travelpayouts_flights"] = 0

    conn = get_connection()
    try:
        conn.executemany(
            """
            INSERT OR IGNORE INTO cities
            (id, name_ar, name_en, country_code, country_ar, country_en, currency, is_popular)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            CITIES,
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO operators
            (id, name_ar, name_en, mode, country_code, rating, reviews_count, logo_color, logo_initials, website_url, cpc_rate_usd, affiliate_pct)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            OPERATORS,
        )
        ensure_flight_operators(conn)
        # Remove old rows for operators that returned fresh live data
        synced_ops = {t["operator_id"] for t in live_trips}
        for op_id in synced_ops:
            conn.execute("DELETE FROM trips WHERE operator_id = ?", (op_id,))

        for t in live_trips:
            conn.execute(
                """
                INSERT INTO trips (
                    operator_id, origin_city_id, dest_city_id, mode,
                    departure_time, arrival_time, duration_mins, price, currency,
                    seat_class_ar, seat_class_en,
                    boarding_point_ar, boarding_point_en,
                    dropoff_point_ar, dropoff_point_en,
                    amenities_json, seats_available, is_sponsored,
                    data_source, external_id, booking_url, last_synced_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    t["operator_id"],
                    t["origin_city_id"],
                    t["dest_city_id"],
                    t["mode"],
                    t["departure_time"],
                    t["arrival_time"],
                    t["duration_mins"],
                    t["price"],
                    t["currency"],
                    t["seat_class_ar"],
                    t["seat_class_en"],
                    t["boarding_point_ar"],
                    t["boarding_point_en"],
                    t["dropoff_point_ar"],
                    t["dropoff_point_en"],
                    t["amenities_json"],
                    t["seats_available"],
                    t["is_sponsored"],
                    t["data_source"],
                    t["external_id"],
                    t["booking_url"],
                    t["last_synced_at"],
                ),
            )
        conn.commit()
    finally:
        conn.close()

    return {
        "date": target_date,
        "total_synced": len(live_trips),
        "by_operator": report,
        "diagnostics": diagnostics,
    }


if __name__ == "__main__":
    res = sync_egypt_live()
    print("SYNC RESULT:", res)
