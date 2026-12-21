"""
Live Go Bus Connector using Go Bus's public /api/getTrips JSON endpoint.
"""
import datetime
import json
from typing import Dict, List, Tuple

import httpx


# (origin_masar_id, dest_masar_id, from_station_code, to_station_code)
GOBUS_ROUTES: List[Tuple[str, str, int, int]] = [
    ("cairo", "sharm", 8, 3),
    ("sharm", "cairo", 3, 8),
    ("cairo", "hurghada", 8, 1),
    ("hurghada", "cairo", 1, 8),
    ("cairo", "alex", 8, 64),
    ("alex", "cairo", 64, 8),
    ("cairo", "dahab", 8, 40),
    ("dahab", "cairo", 40, 8),
    ("cairo", "elgouna", 8, 7),
    ("elgouna", "cairo", 7, 8),
    ("cairo", "sokhna", 8, 26),
    ("sokhna", "cairo", 26, 8),
    ("cairo", "marsa_alam", 8, 23),
    ("marsa_alam", "cairo", 23, 8),
    ("cairo", "sahl_hasheesh", 8, 22),
    ("cairo", "matrouh", 8, 68),
    ("cairo", "north_coast", 8, 66),
    ("cairo", "nuweiba", 8, 106),
    ("cairo", "taba", 8, 129),
    ("cairo", "ras_sedr", 8, 196),
    ("cairo", "portsaid", 8, 78),
    ("portsaid", "cairo", 78, 8),
    ("cairo", "damietta", 8, 100),
    ("damietta", "cairo", 100, 8),
    ("cairo", "mansoura", 8, 30),
    ("cairo", "minya", 8, 104),
    ("cairo", "assiut", 8, 36),
    ("cairo", "qena", 8, 63),
    ("cairo", "luxor", 8, 57),
    ("luxor", "cairo", 57, 8),
]

AMENITY_MAP = {
    "conditioner": "ac",
    "tv": "screen",
    "wifi": "wifi",
    "usb": "usb",
    "snack": "snack",
    "food": "snack",
    "wc": "recline",
}


def _add_mins(hhmm: str, mins: int) -> str:
    h, m = map(int, hhmm.split(":"))
    tot = (h * 60 + m + mins) % (24 * 60)
    return f"{tot // 60:02d}:{tot % 60:02d}"


def fetch_gobus_live(travel_date: str) -> List[Dict]:
    """
    travel_date: ISO 'YYYY-MM-DD' -> converted to 'DD/MM/YYYY' for Go Bus API.
    """
    try:
        dt = datetime.date.fromisoformat(travel_date)
    except ValueError:
        dt = datetime.date.today() + datetime.timedelta(days=1)
    gb_date = dt.strftime("%d/%m/%Y")

    results: List[Dict] = []
    seen = set()
    synced_at = datetime.datetime.now().isoformat(timespec="seconds")

    with httpx.Client(timeout=15.0) as client:
        for origin_id, dest_id, from_code, to_code in GOBUS_ROUTES:
            try:
                r = client.get(
                    "https://go-bus.com/api/getTrips",
                    params={"From": from_code, "To": to_code, "tripDate": gb_date},
                )
                if r.status_code != 200:
                    continue
                trips = r.json()
                if not isinstance(trips, list):
                    continue
            except Exception:
                continue

            for item in trips:
                if not item.get("CanRes", True):
                    continue
                price = float(item.get("TripPrice") or 0)
                if price <= 0:
                    continue

                ext_id = f"gobus_{item.get('TripData_Id')}_{item.get('TripSubData_Id')}"
                if ext_id in seen:
                    continue
                seen.add(ext_id)

                dep_iso = str(item.get("TripDateTime") or "")
                dep_hhmm = dep_iso[11:16] if len(dep_iso) >= 16 else "08:00"
                hours = int(item.get("TimeHours") or 0)
                minutes = int(item.get("TimeMinutes") or 0)
                dur = hours * 60 + minutes
                if dur <= 0:
                    dur = 360
                arr_hhmm = _add_mins(dep_hhmm, dur)

                raw_amenities = item.get("Srv_ImgNames") or []
                amenities = sorted({AMENITY_MAP.get(str(a).lower(), "ac") for a in raw_amenities}) or ["ac"]

                class_ar = (item.get("TripServKind_NameA") or "Go Bus").strip()
                class_en = (item.get("TripServKind_NameE") or class_ar).strip()
                board_ar = (item.get("TripOfficeFrom_NameA") or "محطة جو باص").strip()
                board_en = (item.get("TripOfficeFrom_NameE") or board_ar).strip()
                drop_ar = (item.get("TripOfficeTo_NameA") or "محطة الوصول").strip()
                drop_en = (item.get("TripOfficeTo_NameE") or drop_ar).strip()
                remain = int(item.get("RemainChairs") or 10)

                results.append(
                    {
                        "operator_id": "gobus",
                        "origin_city_id": origin_id,
                        "dest_city_id": dest_id,
                        "mode": "bus",
                        "departure_time": dep_hhmm,
                        "arrival_time": arr_hhmm,
                        "duration_mins": dur,
                        "price": price,
                        "currency": "EGP",
                        "seat_class_ar": class_ar,
                        "seat_class_en": class_en,
                        "boarding_point_ar": board_ar,
                        "boarding_point_en": board_en,
                        "dropoff_point_ar": drop_ar,
                        "dropoff_point_en": drop_en,
                        "amenities_json": json.dumps(amenities),
                        "seats_available": remain,
                        "is_sponsored": 0,
                        "data_source": "live",
                        "external_id": ext_id,
                        "booking_url": "https://go-bus.com",
                        "last_synced_at": synced_at,
                    }
                )
    return results
