"""
Live Domestic Flights Connector powered by Travelpayouts Aviasales Data API v3.
Produces real live fares and direct affiliate deep links with the partner's Marker ID.
"""
import datetime
import json
import os
from pathlib import Path
from typing import Dict, List, Tuple

import httpx

BASE_DIR = Path(__file__).resolve().parent.parent.parent

AIRLINE_MAP = {
    "MS": ("egyptair", "مصر للطيران", "EgyptAir", "EG", "#1E3A8A"),
    "SM": ("aircairo", "إير كايرو", "Air Cairo", "EG", "#0284C7"),
    "NP": ("nileair", "النيل للطيران", "Nile Air", "EG", "#0369A1"),
    "NE": ("nesma", "نسما للطيران", "Nesma Airlines", "EG", "#0E7490"),
    "XY": ("flynas", "طيران ناس", "flynas", "SA", "#00A88F"),
    "F3": ("flyadeal", "طيران أديل", "flyadeal", "SA", "#6D28D9"),
    "SV": ("saudia", "الخطوط السعودية", "Saudia", "SA", "#065F46"),
}

AIRPORT_INFO = {
    "CAI": ("cairo", "مطار القاهرة الدولي", "Cairo Intl (CAI)"),
    "SSH": ("sharm", "مطار شرم الشيخ الدولي", "Sharm Airport (SSH)"),
    "HRG": ("hurghada", "مطار الغردقة الدولي", "Hurghada Airport (HRG)"),
    "LXR": ("luxor", "مطار الأقصر الدولي", "Luxor Airport (LXR)"),
    "ASW": ("aswan", "مطار أسوان الدولي", "Aswan Airport (ASW)"),
    "RUH": ("riyadh", "مطار الملك خالد - الرياض", "Riyadh (RUH)"),
    "JED": ("jeddah", "مطار الملك عبدالعزيز - جدة", "Jeddah (JED)"),
    "DMM": ("dammam", "مطار الملك فهد - الدمام", "Dammam (DMM)"),
    "MED": ("madinah", "مطار الأمير محمد - المدينة", "Madinah (MED)"),
}

FLIGHT_ROUTES: List[Tuple[str, str, str]] = [
    ("CAI", "SSH", "EGP"),
    ("SSH", "CAI", "EGP"),
    ("CAI", "HRG", "EGP"),
    ("HRG", "CAI", "EGP"),
    ("CAI", "LXR", "EGP"),
    ("CAI", "ASW", "EGP"),
    ("RUH", "JED", "USD"),
    ("JED", "RUH", "USD"),
    ("RUH", "DMM", "USD"),
    ("RUH", "MED", "USD"),
]


def _load_env() -> Tuple[str, str]:
    token = os.environ.get("TRAVELPAYOUTS_TOKEN", "")
    marker = os.environ.get("TRAVELPAYOUTS_MARKER", "")
    env_file = BASE_DIR / ".env"
    if (not token or not marker) and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == "TRAVELPAYOUTS_TOKEN" and not token:
                    token = v.strip()
                elif k.strip() == "TRAVELPAYOUTS_MARKER" and not marker:
                    marker = v.strip()
    return token, marker


def _add_mins(hhmm: str, mins: int) -> str:
    h, m = map(int, hhmm.split(":"))
    tot = (h * 60 + m + mins) % (24 * 60)
    return f"{tot // 60:02d}:{tot % 60:02d}"


def ensure_flight_operators(conn) -> None:
    for code, (op_id, name_ar, name_en, country, color) in AIRLINE_MAP.items():
        conn.execute(
            """
            INSERT OR IGNORE INTO operators
            (id, name_ar, name_en, mode, country_code, rating, reviews_count, logo_color, logo_initials, website_url, cpc_rate_usd, affiliate_pct)
            VALUES (?, ?, ?, 'flight', ?, 4.3, 1800, ?, ?, 'https://www.aviasales.com', 0.25, 2.5)
            """,
            (op_id, name_ar, name_en, country, color, code),
        )


def fetch_travelpayouts_flights_live() -> List[Dict]:
    token, marker = _load_env()
    if not token:
        return []

    results: List[Dict] = []
    synced_at = datetime.datetime.now().isoformat(timespec="seconds")

    with httpx.Client(timeout=12.0) as client:
        for orig_iata, dest_iata, req_curr in FLIGHT_ROUTES:
            try:
                r = client.get(
                    "https://api.travelpayouts.com/aviasales/v3/prices_for_dates",
                    params={
                        "origin": orig_iata,
                        "destination": dest_iata,
                        "currency": req_curr.lower(),
                        "one_way": "true",
                        "direct": "true",
                        "limit": 4,
                        "sorting": "price",
                        "token": token,
                    },
                )
                if r.status_code != 200:
                    continue
                payload = r.json()
                if not payload.get("success"):
                    continue
            except Exception:
                continue

            orig_city, board_ar, board_en = AIRPORT_INFO[orig_iata]
            dest_city, drop_ar, drop_en = AIRPORT_INFO[dest_iata]

            for item in payload.get("data", []):
                airline_code = (item.get("airline") or "").upper()
                if airline_code not in AIRLINE_MAP:
                    continue
                op_id = AIRLINE_MAP[airline_code][0]
                price = float(item.get("price") or 0)
                if price <= 0:
                    continue

                # Convert Saudi USD fares to SAR for clean local display
                currency = req_curr
                if orig_iata in ("RUH", "JED", "DMM", "MED") and req_curr == "USD":
                    price = round(price * 3.75, 0)
                    currency = "SAR"

                dep_iso = item.get("departure_at") or ""
                dep_hhmm = dep_iso[11:16] if len(dep_iso) >= 16 else "10:00"
                dur = int(item.get("duration") or 65)
                arr_hhmm = _add_mins(dep_hhmm, dur)
                rel_link = item.get("link") or ""
                if rel_link.startswith("/"):
                    sep = "&" if "?" in rel_link else "?"
                    deep_url = f"https://www.aviasales.com{rel_link}{sep}marker={marker}"
                else:
                    deep_url = f"https://www.aviasales.com/?marker={marker}"

                flight_num = item.get("flight_number") or ""
                ext_id = f"tp_{airline_code}_{orig_iata}_{dest_iata}_{dep_iso[:16]}"
                results.append(
                    {
                        "operator_id": op_id,
                        "origin_city_id": orig_city,
                        "dest_city_id": dest_city,
                        "mode": "flight",
                        "departure_time": dep_hhmm,
                        "arrival_time": arr_hhmm,
                        "duration_mins": dur,
                        "price": price,
                        "currency": currency,
                        "seat_class_ar": f"درجة اقتصادية • رحلة {airline_code}{flight_num}".strip(),
                        "seat_class_en": f"Economy • Flight {airline_code}{flight_num}".strip(),
                        "boarding_point_ar": board_ar,
                        "boarding_point_en": board_en,
                        "dropoff_point_ar": drop_ar,
                        "dropoff_point_en": drop_en,
                        "amenities_json": json.dumps(["ac", "baggage"]),
                        "seats_available": 9,
                        "is_sponsored": 0,
                        "data_source": "live",
                        "external_id": ext_id,
                        "booking_url": deep_url,
                        "last_synced_at": synced_at,
                    }
                )
    return results
