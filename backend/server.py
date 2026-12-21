import datetime
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import tornado.ioloop
import tornado.web

from backend.connectors.sync import sync_egypt_live
from backend.database import get_connection, row_to_dict
from backend.seed import seed_database

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

EXCHANGE_RATES_TO_USD = {
    "USD": 1.0,
    "EGP": 49.5,
    "SAR": 3.75,
    "AED": 3.67,
    "JOD": 0.71,
}

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "masar2026")

EST_CONVERSION_RATE = 0.10  # Industry benchmark: ~10% of high-intent metasearch clicks convert


def convert_price(amount: float, from_curr: str, to_curr: str) -> float:
    if from_curr == to_curr or to_curr not in EXCHANGE_RATES_TO_USD or from_curr not in EXCHANGE_RATES_TO_USD:
        return round(amount, 2)
    usd = amount / EXCHANGE_RATES_TO_USD[from_curr]
    return round(usd * EXCHANGE_RATES_TO_USD[to_curr], 2)


def time_bucket(dep_time: str) -> str:
    try:
        hour = int(dep_time.split(":")[0])
    except Exception:
        return "morning"
    if 0 <= hour < 6:
        return "night"
    if 6 <= hour < 12:
        return "morning"
    if 12 <= hour < 18:
        return "afternoon"
    return "evening"


def build_tracked_url(base_url: str, origin: str, dest: str, travel_date: str, passengers: int) -> str:
    """
    Build a deep-linked & referral-tracked URL.
    If base_url already contains operator search params (e.g. SuperJet / HighBus),
    dynamically update go_date, back_date, and seats to match the user's exact selection!
    """
    parsed = urlparse(base_url)
    q = dict(parse_qsl(parsed.query, keep_blank_values=True))

    # Update live operator deep-link parameters if present
    if "go_date" in q:
        q["go_date"] = travel_date
    if "back_date" in q:
        q["back_date"] = travel_date
    if "seats" in q:
        q["seats"] = str(passengers)
    if "departureDate" in q:
        q["departureDate"] = travel_date
    if "pax" in q:
        q["pax"] = str(passengers)

    # Always attach MasarScan referral tracking parameters
    q["utm_source"] = "masarscan"
    q["utm_medium"] = "metasearch"
    q["utm_campaign"] = f"{origin}_to_{dest}"
    q["ref"] = "masarscan"
    if "go_date" not in q:
        q["date"] = travel_date
    if "seats" not in q:
        q["pax"] = str(passengers)

    return urlunparse(parsed._replace(query=urlencode(q)))


class BaseAPIHandler(tornado.web.RequestHandler):
    def set_default_headers(self):
        self.set_header("Content-Type", "application/json; charset=utf-8")
        self.set_header("Access-Control-Allow-Origin", "*")
        self.set_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.set_header("Access-Control-Allow-Headers", "Content-Type, X-Admin-Key")

    def require_admin(self) -> bool:
        key = self.request.headers.get("X-Admin-Key", "").strip()
        if key != ADMIN_PASSWORD:
            self.write_json({"error": "غير مصرح — يرجى تسجيل الدخول كأدمن"}, status=401)
            return False
        return True

    def options(self, *args, **kwargs):
        self.set_status(204)
        self.finish()

    def write_json(self, payload: Any, status: int = 200):
        self.set_status(status)
        self.finish(json.dumps(payload, ensure_ascii=False))

    def parse_json_body(self) -> Dict[str, Any]:
        try:
            return json.loads(self.request.body.decode("utf-8") or "{}")
        except Exception:
            return {}


class CitiesHandler(BaseAPIHandler):
    def get(self):
        country = self.get_argument("country", "").strip().upper()
        conn = get_connection()
        try:
            if country and country != "ALL":
                rows = conn.execute(
                    "SELECT * FROM cities WHERE country_code = ? ORDER BY is_popular DESC, name_ar ASC",
                    (country,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM cities ORDER BY is_popular DESC, country_code ASC, name_ar ASC"
                ).fetchall()
            self.write_json({"cities": [dict(r) for r in rows]})
        finally:
            conn.close()


class OperatorsHandler(BaseAPIHandler):
    def get(self):
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM operators ORDER BY country_code, mode, name_ar").fetchall()
            self.write_json({"operators": [dict(r) for r in rows]})
        finally:
            conn.close()


class PopularRoutesHandler(BaseAPIHandler):
    def get(self):
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT
                    t.origin_city_id,
                    t.dest_city_id,
                    c1.name_ar AS origin_ar, c1.name_en AS origin_en, c1.country_code,
                    c2.name_ar AS dest_ar, c2.name_en AS dest_en,
                    MIN(t.price) AS min_price,
                    t.currency,
                    COUNT(*) AS trips_count
                FROM trips t
                JOIN cities c1 ON c1.id = t.origin_city_id
                JOIN cities c2 ON c2.id = t.dest_city_id
                GROUP BY t.origin_city_id, t.dest_city_id
                ORDER BY trips_count DESC
                LIMIT 8
                """
            ).fetchall()
            self.write_json({"routes": [dict(r) for r in rows]})
        finally:
            conn.close()


class SearchTripsHandler(BaseAPIHandler):
    def get(self):
        origin = self.get_argument("from", "").strip()
        dest = self.get_argument("to", "").strip()
        date_str = self.get_argument("date", "").strip() or datetime.date.today().isoformat()
        passengers = max(1, int(self.get_argument("passengers", "1")))
        mode = self.get_argument("mode", "all").strip().lower()
        sort_by = self.get_argument("sort", "best").strip().lower()
        time_filter = self.get_argument("time", "all").strip().lower()
        operator_filter = self.get_argument("operator", "").strip()
        max_price_arg = self.get_argument("max_price", "").strip()
        display_currency = self.get_argument("currency", "").strip().upper()

        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT
                    t.*,
                    o.name_ar AS operator_ar,
                    o.name_en AS operator_en,
                    o.rating AS operator_rating,
                    o.reviews_count AS operator_reviews,
                    o.logo_color,
                    o.logo_initials,
                    o.website_url,
                    o.cpc_rate_usd,
                    o.affiliate_pct,
                    c1.name_ar AS origin_ar,
                    c1.name_en AS origin_en,
                    c2.name_ar AS dest_ar,
                    c2.name_en AS dest_en
                FROM trips t
                JOIN operators o ON o.id = t.operator_id
                JOIN cities c1 ON c1.id = t.origin_city_id
                JOIN cities c2 ON c2.id = t.dest_city_id
                WHERE t.origin_city_id = ? AND t.dest_city_id = ? AND t.seats_available >= ?
                """,
                (origin, dest, passengers),
            ).fetchall()

            all_trips: List[Dict[str, Any]] = [row_to_dict(r) for r in rows]

            base_currency = all_trips[0]["currency"] if all_trips else "EGP"
            target_currency = display_currency if display_currency in EXCHANGE_RATES_TO_USD else base_currency

            for trip in all_trips:
                trip["display_price"] = convert_price(trip["price"], trip["currency"], target_currency)
                trip["display_currency"] = target_currency
                trip["total_display_price"] = round(trip["display_price"] * passengers, 2)
                trip["time_bucket"] = time_bucket(trip["departure_time"])
                trip["badges"] = []

            mode_summary: Dict[str, Any] = {}
            for m in ("all", "bus", "train", "flight"):
                subset = all_trips if m == "all" else [t for t in all_trips if t["mode"] == m]
                if subset:
                    mode_summary[m] = {
                        "count": len(subset),
                        "min_price": min(t["display_price"] for t in subset),
                        "min_duration": min(t["duration_mins"] for t in subset),
                        "currency": target_currency,
                    }
                else:
                    mode_summary[m] = {"count": 0, "min_price": None, "min_duration": None, "currency": target_currency}

            if all_trips:
                cheapest_id = min(all_trips, key=lambda x: x["display_price"])["id"]
                fastest_id = min(all_trips, key=lambda x: x["duration_mins"])["id"]
                max_p = max(t["display_price"] for t in all_trips) or 1
                max_d = max(t["duration_mins"] for t in all_trips) or 1
                best_id = min(
                    all_trips,
                    key=lambda x: (x["display_price"] / max_p) * 0.55
                    + (x["duration_mins"] / max_d) * 0.35
                    - (x["operator_rating"] / 5.0) * 0.10,
                )["id"]

                for t in all_trips:
                    if t["id"] == cheapest_id:
                        t["badges"].append("cheapest")
                    if t["id"] == fastest_id:
                        t["badges"].append("fastest")
                    if t["id"] == best_id:
                        t["badges"].append("best_value")
                    if t["is_sponsored"]:
                        t["badges"].append("sponsored")

            filtered = all_trips
            if mode in ("bus", "train", "flight"):
                filtered = [t for t in filtered if t["mode"] == mode]
            if time_filter in ("night", "morning", "afternoon", "evening"):
                filtered = [t for t in filtered if t["time_bucket"] == time_filter]
            if operator_filter:
                allowed_ops = set(operator_filter.split(","))
                filtered = [t for t in filtered if t["operator_id"] in allowed_ops]
            if max_price_arg:
                try:
                    mp = float(max_price_arg)
                    filtered = [t for t in filtered if t["display_price"] <= mp]
                except ValueError:
                    pass

            if sort_by == "cheapest":
                filtered.sort(key=lambda x: (x["display_price"], x["duration_mins"]))
            elif sort_by == "fastest":
                filtered.sort(key=lambda x: (x["duration_mins"], x["display_price"]))
            elif sort_by == "earliest":
                filtered.sort(key=lambda x: x["departure_time"])
            else:
                max_p = max((t["display_price"] for t in filtered), default=1) or 1
                max_d = max((t["duration_mins"] for t in filtered), default=1) or 1
                filtered.sort(
                    key=lambda x: (
                        0 if x["is_sponsored"] else 1,
                        (x["display_price"] / max_p) * 0.55 + (x["duration_mins"] / max_d) * 0.35 - (x["operator_rating"] / 5.0) * 0.10,
                    )
                )

            try:
                base_date = datetime.date.fromisoformat(date_str)
            except ValueError:
                base_date = datetime.date.today()

            min_base_price = min((t["display_price"] for t in all_trips), default=None)
            flex_dates = []
            for offset in range(-2, 5):
                d = base_date + datetime.timedelta(days=offset)
                if min_base_price is not None:
                    factor = 1.08 if d.weekday() in (3, 4) else (0.95 if d.weekday() in (0, 1) else 1.0)
                    est = round(min_base_price * factor, 0)
                else:
                    est = None
                flex_dates.append(
                    {
                        "date": d.isoformat(),
                        "min_price": est,
                        "currency": target_currency,
                        "is_selected": d == base_date,
                    }
                )

            route_ops = {}
            for t in all_trips:
                route_ops[t["operator_id"]] = {
                    "id": t["operator_id"],
                    "name_ar": t["operator_ar"],
                    "name_en": t["operator_en"],
                    "mode": t["mode"],
                }

            self.write_json(
                {
                    "query": {
                        "from": origin,
                        "to": dest,
                        "date": base_date.isoformat(),
                        "passengers": passengers,
                        "currency": target_currency,
                    },
                    "mode_summary": mode_summary,
                    "flex_dates": flex_dates,
                    "route_operators": list(route_ops.values()),
                    "max_route_price": max((t["display_price"] for t in all_trips), default=0),
                    "trips": filtered,
                }
            )
        finally:
            conn.close()


class OutboundClickHandler(BaseAPIHandler):
    """Logs a Skyscanner-style referral click and returns the tracked operator URL."""

    def post(self):
        data = self.parse_json_body()
        trip_id = data.get("trip_id")
        travel_date = (data.get("travel_date") or datetime.date.today().isoformat()).strip()
        passengers = max(1, int(data.get("passengers_count", 1)))

        if not trip_id:
            self.write_json({"error": "trip_id مطلوب"}, status=400)
            return

        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT
                    t.*,
                    o.name_ar AS operator_ar, o.name_en AS operator_en,
                    o.website_url, o.cpc_rate_usd, o.affiliate_pct,
                    c1.name_ar AS origin_ar, c1.name_en AS origin_en,
                    c2.name_ar AS dest_ar, c2.name_en AS dest_en
                FROM trips t
                JOIN operators o ON o.id = t.operator_id
                JOIN cities c1 ON c1.id = t.origin_city_id
                JOIN cities c2 ON c2.id = t.dest_city_id
                WHERE t.id = ?
                """,
                (int(trip_id),),
            ).fetchone()

            if not row:
                self.write_json({"error": "الرحلة غير موجودة"}, status=404)
                return

            base_target = row["booking_url"] if row["booking_url"] else row["website_url"]
            target_url = build_tracked_url(
                base_target,
                row["origin_city_id"],
                row["dest_city_id"],
                travel_date,
                passengers,
            )

            total_ticket_usd = convert_price(float(row["price"]) * passengers, row["currency"], "USD")
            est_cpc_usd = round(float(row["cpc_rate_usd"]), 3)
            # Expected affiliate revenue per click = ticket value * affiliate% * 10% conversion rate
            est_affiliate_usd = round(total_ticket_usd * (float(row["affiliate_pct"]) / 100.0) * EST_CONVERSION_RATE, 3)
            created_at = datetime.datetime.now().isoformat(timespec="seconds")

            cur = conn.execute(
                """
                INSERT INTO outbound_clicks (
                    trip_id, operator_id, origin_city_id, dest_city_id,
                    travel_date, passengers_count, quoted_price, currency,
                    est_cpc_usd, est_affiliate_value, target_url, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"],
                    row["operator_id"],
                    row["origin_city_id"],
                    row["dest_city_id"],
                    travel_date,
                    passengers,
                    float(row["price"]) * passengers,
                    row["currency"],
                    est_cpc_usd,
                    est_affiliate_usd,
                    target_url,
                    created_at,
                ),
            )
            conn.commit()

            self.write_json(
                {
                    "click_id": cur.lastrowid,
                    "operator_ar": row["operator_ar"],
                    "operator_en": row["operator_en"],
                    "target_url": target_url,
                    "est_cpc_usd": est_cpc_usd,
                    "est_affiliate_usd": est_affiliate_usd,
                },
                status=201,
            )
        finally:
            conn.close()


class AdminLoginHandler(BaseAPIHandler):
    def post(self):
        data = self.parse_json_body()
        pwd = (data.get("password") or "").strip()
        if pwd == ADMIN_PASSWORD:
            self.write_json({"status": "ok"})
        else:
            self.write_json({"error": "كلمة المرور غير صحيحة"}, status=401)


class AnalyticsHandler(BaseAPIHandler):
    """Founder & Partner Pitch Dashboard: click referrals & estimated CPC/Affiliate revenue."""

    def get(self):
        if not self.require_admin():
            return
        conn = get_connection()
        try:
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_clicks,
                    COALESCE(SUM(est_cpc_usd), 0) AS total_cpc_usd,
                    COALESCE(SUM(est_affiliate_value), 0) AS total_affiliate_usd,
                    COALESCE(SUM(passengers_count), 0) AS total_passengers
                FROM outbound_clicks
                """
            ).fetchone()

            by_operator = conn.execute(
                """
                SELECT
                    o.id,
                    o.name_ar,
                    o.name_en,
                    o.mode,
                    o.country_code,
                    o.logo_color,
                    o.logo_initials,
                    o.website_url,
                    o.cpc_rate_usd,
                    o.affiliate_pct,
                    COUNT(oc.id) AS clicks,
                    COALESCE(SUM(oc.passengers_count), 0) AS passengers,
                    ROUND(COALESCE(SUM(oc.est_cpc_usd), 0), 2) AS est_cpc_usd,
                    ROUND(COALESCE(SUM(oc.est_affiliate_value), 0), 2) AS est_affiliate_usd
                FROM operators o
                LEFT JOIN outbound_clicks oc ON oc.operator_id = o.id
                GROUP BY o.id
                HAVING clicks > 0
                ORDER BY clicks DESC
                """
            ).fetchall()

            recent_clicks = conn.execute(
                """
                SELECT
                    oc.*,
                    o.name_ar AS operator_ar, o.name_en AS operator_en,
                    c1.name_ar AS origin_ar, c1.name_en AS origin_en,
                    c2.name_ar AS dest_ar, c2.name_en AS dest_en
                FROM outbound_clicks oc
                JOIN operators o ON o.id = oc.operator_id
                JOIN cities c1 ON c1.id = oc.origin_city_id
                JOIN cities c2 ON c2.id = oc.dest_city_id
                ORDER BY oc.id DESC
                LIMIT 20
                """
            ).fetchall()

            self.write_json(
                {
                    "summary": {
                        "total_clicks": totals["total_clicks"],
                        "total_passengers": totals["total_passengers"],
                        "total_cpc_usd": round(float(totals["total_cpc_usd"]), 2),
                        "total_affiliate_usd": round(float(totals["total_affiliate_usd"]), 2),
                    },
                    "by_operator": [dict(r) for r in by_operator],
                    "recent_clicks": [dict(r) for r in recent_clicks],
                }
            )
        finally:
            conn.close()


class PriceAlertsHandler(BaseAPIHandler):
    def post(self):
        data = self.parse_json_body()
        origin = (data.get("origin_city_id") or "").strip()
        dest = (data.get("dest_city_id") or "").strip()
        contact = (data.get("contact") or "").strip()
        max_price = data.get("max_price")

        if not origin or not dest or not contact:
            self.write_json({"error": "يرجى إدخال وسيلة التواصل والخط المطلوب"}, status=400)
            return

        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO price_alerts (origin_city_id, dest_city_id, max_price, contact, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (origin, dest, max_price, contact, datetime.datetime.now().isoformat(timespec="seconds")),
            )
            conn.commit()
            self.write_json({"status": "ok", "message": "تم تفعيل تنبيه السعر بنجاح"}, status=201)
        finally:
            conn.close()


class PartnerStatsHandler(BaseAPIHandler):
    def get(self):
        if not self.require_admin():
            return
        conn = get_connection()
        try:
            trips_count = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
            clicks_count = conn.execute("SELECT COUNT(*) FROM outbound_clicks").fetchone()[0]
            operators_count = conn.execute("SELECT COUNT(*) FROM operators").fetchone()[0]
            alerts_count = conn.execute("SELECT COUNT(*) FROM price_alerts").fetchone()[0]
            recent_trips = conn.execute(
                """
                SELECT
                    t.*,
                    o.name_ar AS operator_ar, o.name_en AS operator_en,
                    c1.name_ar AS origin_ar, c1.name_en AS origin_en,
                    c2.name_ar AS dest_ar, c2.name_en AS dest_en
                FROM trips t
                JOIN operators o ON o.id = t.operator_id
                JOIN cities c1 ON c1.id = t.origin_city_id
                JOIN cities c2 ON c2.id = t.dest_city_id
                ORDER BY t.id DESC
                LIMIT 25
                """
            ).fetchall()
            self.write_json(
                {
                    "stats": {
                        "trips_count": trips_count,
                        "clicks_count": clicks_count,
                        "operators_count": operators_count,
                        "alerts_count": alerts_count,
                    },
                    "trips": [row_to_dict(r) for r in recent_trips],
                }
            )
        finally:
            conn.close()


class PartnerTripsHandler(BaseAPIHandler):
    def post(self):
        if not self.require_admin():
            return
        data = self.parse_json_body()
        required = ["operator_id", "origin_city_id", "dest_city_id", "departure_time", "arrival_time", "duration_mins", "price"]
        for field in required:
            if not data.get(field):
                self.write_json({"error": f"الحقل {field} مطلوب"}, status=400)
                return

        if data["origin_city_id"] == data["dest_city_id"]:
            self.write_json({"error": "مدينة المغادرة والوصول لا يمكن أن تكونا متطابقتين"}, status=400)
            return

        conn = get_connection()
        try:
            op = conn.execute("SELECT * FROM operators WHERE id = ?", (data["operator_id"],)).fetchone()
            city = conn.execute("SELECT * FROM cities WHERE id = ?", (data["origin_city_id"],)).fetchone()
            if not op or not city:
                self.write_json({"error": "الشركة أو المدينة غير صحيحة"}, status=400)
                return

            amenities = data.get("amenities") or ["ac", "usb"]
            cur = conn.execute(
                """
                INSERT INTO trips (
                    operator_id, origin_city_id, dest_city_id, mode,
                    departure_time, arrival_time, duration_mins, price, currency,
                    seat_class_ar, seat_class_en,
                    boarding_point_ar, boarding_point_en,
                    dropoff_point_ar, dropoff_point_en,
                    amenities_json, seats_available, is_sponsored
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["operator_id"],
                    data["origin_city_id"],
                    data["dest_city_id"],
                    op["mode"],
                    data["departure_time"],
                    data["arrival_time"],
                    int(data["duration_mins"]),
                    float(data["price"]),
                    data.get("currency") or city["currency"],
                    data.get("seat_class_ar") or "VIP مكيف",
                    data.get("seat_class_en") or "VIP AC",
                    data.get("boarding_point_ar") or "المحطة الرئيسية",
                    data.get("boarding_point_en") or "Main Station",
                    data.get("dropoff_point_ar") or "محطة الوصول الرئيسية",
                    data.get("dropoff_point_en") or "Arrival Station",
                    json.dumps(amenities),
                    int(data.get("seats_available", 30)),
                    1 if data.get("is_sponsored") else 0,
                ),
            )
            conn.commit()
            self.write_json({"status": "created", "trip_id": cur.lastrowid}, status=201)
        finally:
            conn.close()


class PartnerTripDetailHandler(BaseAPIHandler):
    def delete(self, trip_id: str):
        if not self.require_admin():
            return
        conn = get_connection()
        try:
            cur = conn.execute("DELETE FROM trips WHERE id = ?", (int(trip_id),))
            conn.commit()
            if cur.rowcount == 0:
                self.write_json({"error": "الرحلة غير موجودة"}, status=404)
                return
            self.write_json({"status": "deleted"})
        finally:
            conn.close()


SYNC_INTERVAL_MINS = int(os.environ.get("SYNC_INTERVAL_MINS", "30"))
SYNC_STATE: Dict[str, Any] = {
    "auto_refresh_enabled": True,
    "interval_mins": SYNC_INTERVAL_MINS,
    "last_synced_at": None,
    "last_result": None,
}


def _auto_sync_loop():
    """Background worker that refreshes live operator prices every SYNC_INTERVAL_MINS."""
    while True:
        try:
            res = sync_egypt_live()
            SYNC_STATE["last_synced_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            SYNC_STATE["last_result"] = res
            print(f"[AutoSync] Synced {res['total_synced']} live trips ({res['by_operator']})", flush=True)
        except Exception as e:
            print(f"[AutoSync] Error: {e}", flush=True)
        time.sleep(max(5, SYNC_INTERVAL_MINS) * 60)


class SyncEgyptHandler(BaseAPIHandler):
    def get(self):
        conn = get_connection()
        try:
            live_count = conn.execute("SELECT COUNT(*) FROM trips WHERE data_source = 'live'").fetchone()[0]
            latest = conn.execute("SELECT MAX(last_synced_at) FROM trips WHERE data_source = 'live'").fetchone()[0]
            self.write_json(
                {
                    "auto_refresh_enabled": SYNC_STATE["auto_refresh_enabled"],
                    "interval_mins": SYNC_STATE["interval_mins"],
                    "live_trips_count": live_count,
                    "last_synced_at": SYNC_STATE["last_synced_at"] or latest,
                    "last_result": SYNC_STATE["last_result"],
                }
            )
        finally:
            conn.close()

    def post(self):
        if not self.require_admin():
            return
        data = self.parse_json_body()
        travel_date = (data.get("date") or "").strip() or None
        result = sync_egypt_live(travel_date)
        SYNC_STATE["last_synced_at"] = datetime.datetime.now().isoformat(timespec="seconds")
        SYNC_STATE["last_result"] = result
        self.write_json(result, status=200)


class RobotsHandler(tornado.web.RequestHandler):
    def get(self):
        self.set_header("Content-Type", "text/plain; charset=utf-8")
        base_url = f"{self.request.protocol}://{self.request.host}"
        self.finish(f"User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /admin\nSitemap: {base_url}/sitemap.xml\n")


class SitemapHandler(tornado.web.RequestHandler):
    def get(self):
        self.set_header("Content-Type", "application/xml; charset=utf-8")
        base_url = f"{self.request.protocol}://{self.request.host}"
        today = datetime.date.today().isoformat()
        conn = get_connection()
        try:
            routes = conn.execute(
                "SELECT DISTINCT origin_city_id, dest_city_id FROM trips ORDER BY origin_city_id, dest_city_id"
            ).fetchall()
        finally:
            conn.close()

        urls = [
            f"  <url><loc>{base_url}/</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>"
        ]
        for r in routes:
            urls.append(
                f"  <url><loc>{base_url}/route/{r['origin_city_id']}-to-{r['dest_city_id']}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq><priority>0.85</priority></url>"
            )
        xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
        self.finish(xml)


class RouteSEOHandler(tornado.web.RequestHandler):
    """Server-rendered SEO landing page for /route/<origin>-to-<dest>."""

    def get(self, origin_id: str, dest_id: str):
        self.set_header("Content-Type", "text/html; charset=utf-8")
        html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
        conn = get_connection()
        try:
            c1 = conn.execute("SELECT * FROM cities WHERE id = ?", (origin_id,)).fetchone()
            c2 = conn.execute("SELECT * FROM cities WHERE id = ?", (dest_id,)).fetchone()
            stats = conn.execute(
                """
                SELECT COUNT(*) AS cnt, MIN(price) AS min_p, MIN(duration_mins) AS min_d, currency
                FROM trips WHERE origin_city_id = ? AND dest_city_id = ?
                """,
                (origin_id, dest_id),
            ).fetchone()
        finally:
            conn.close()

        if c1 and c2:
            o_ar, d_ar = c1["name_ar"], c2["name_ar"]
            o_en, d_en = c1["name_en"], c2["name_en"]
            cnt = stats["cnt"] if stats and stats["cnt"] else 0
            min_p = int(round(stats["min_p"])) if stats and stats["min_p"] else None
            curr = (stats["currency"] if stats and stats["currency"] else c1["currency"]) or "EGP"
            price_txt = f"تبدأ من {min_p} {curr}" if min_p else "بأفضل الأسعار"
            title = f"مواعيد وأسعار مواصلات {o_ar} إلى {d_ar} ({price_txt}) | مسار سكان"
            desc = f"قارن {cnt} رحلة يومية من {o_ar} إلى {d_ar} ({o_en} to {d_en}) — أتوبيسات Go Bus و Blue Bus و Super Jet وقطارات سكك حديد مصر والطيران الداخلي {price_txt}."
            base_url = f"{self.request.protocol}://{self.request.host}"
            canonical = f"{base_url}/route/{origin_id}-to-{dest_id}"

            faq_ld = json.dumps(
                {
                    "@context": "https://schema.org",
                    "@type": "FAQPage",
                    "mainEntity": [
                        {
                            "@type": "Question",
                            "name": f"كم سعر تذكرة السفر من {o_ar} إلى {d_ar}؟",
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": f"تبدأ أسعار التذاكر من {o_ar} إلى {d_ar} من {min_p} {curr} عبر {cnt} رحلة متاحة للمقارنة على مسار سكان."
                                if min_p
                                else f"يمكنك مقارنة أحدث أسعار الأتوبيسات والقطارات من {o_ar} إلى {d_ar} مباشرة على مسار سكان.",
                            },
                        },
                        {
                            "@type": "Question",
                            "name": f"ما هي وسائل المواصلات المتاحة من {o_ar} إلى {d_ar}؟",
                            "acceptedAnswer": {
                                "@type": "Answer",
                                "text": f"يتوفر على خط {o_ar} - {d_ar} رحلات أتوبيسات (مثل Go Bus و Blue Bus و Super Jet) وقطارات سكك حديد مصر وطيران داخلي حسب الخط.",
                            },
                        },
                    ],
                },
                ensure_ascii=False,
            )

            seo_head = (
                f"<title>{title}</title>\n"
                f'  <meta name="description" content="{desc}" />\n'
                f'  <link rel="canonical" href="{canonical}" />\n'
                f'  <meta property="og:title" content="{title}" />\n'
                f'  <meta property="og:description" content="{desc}" />\n'
                f'  <meta property="og:url" content="{canonical}" />\n'
                f'  <script type="application/ld+json">{faq_ld}</script>\n'
                f'  <script>window.__INITIAL_ROUTE__ = {{from: "{origin_id}", to: "{dest_id}"}};</script>'
            )
            html = html.replace(
                "<title>مسار سكان | MasarScan — محرك مقارنة مواصلات السفر بين المدن</title>",
                seo_head,
                1,
            )
            html = html.replace(
                'data-i18n="heroTitle">قارن كل الأتوبيسات والقطارات والطيران الداخلي في مكان واحد</h1>',
                f'data-i18n="heroTitle">مواعيد وأسعار مواصلات {o_ar} إلى {d_ar} ({price_txt})</h1>',
                1,
            )

        self.finish(html)


class AdminPageHandler(tornado.web.RequestHandler):
    def get(self):
        self.set_header("Content-Type", "text/html; charset=utf-8")
        self.set_header("X-Robots-Tag", "noindex, nofollow")
        admin_path = FRONTEND_DIR / "admin.html"
        self.finish(admin_path.read_text(encoding="utf-8"))


class IndexHandler(tornado.web.RequestHandler):
    def get(self):
        self.set_header("Content-Type", "text/html; charset=utf-8")
        html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
        adsense_id = os.environ.get("ADSENSE_CLIENT_ID", "").strip()
        if adsense_id:
            script = f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={adsense_id}" crossorigin="anonymous"></script>\n</head>'
            html = html.replace("</head>", script, 1)
        self.finish(html)


def make_app() -> tornado.web.Application:
    return tornado.web.Application(
        [
            (r"/api/cities", CitiesHandler),
            (r"/api/operators", OperatorsHandler),
            (r"/api/popular-routes", PopularRoutesHandler),
            (r"/api/trips/search", SearchTripsHandler),
            (r"/api/admin/login", AdminLoginHandler),
            (r"/api/clicks", OutboundClickHandler),
            (r"/api/analytics", AnalyticsHandler),
            (r"/api/alerts", PriceAlertsHandler),
            (r"/api/sync/egypt", SyncEgyptHandler),
            (r"/api/partner/stats", PartnerStatsHandler),
            (r"/api/partner/trips", PartnerTripsHandler),
            (r"/api/partner/trips/([0-9]+)", PartnerTripDetailHandler),
            (r"/robots\.txt", RobotsHandler),
            (r"/sitemap\.xml", SitemapHandler),
            (r"/admin", AdminPageHandler),
            (r"/route/([a-z0-9_]+)-to-([a-z0-9_]+)", RouteSEOHandler),
            (r"/static/(.*)", tornado.web.StaticFileHandler, {"path": str(FRONTEND_DIR)}),
            (r"/", IndexHandler),
        ],
        debug=False,
    )


def main():
    seed_database(force=False)
    port = int(os.environ.get("PORT", "8080"))
    host = os.environ.get("HOST", "0.0.0.0")
    app = make_app()
    app.listen(port, address=host)
    # Launch automatic background live sync daemon thread
    t = threading.Thread(target=_auto_sync_loop, daemon=True)
    t.start()
    print(f"MasarScan server running at http://{host}:{port} (Auto-Sync every {SYNC_INTERVAL_MINS}m)", flush=True)
    tornado.ioloop.IOLoop.current().start()


if __name__ == "__main__":
    main()
