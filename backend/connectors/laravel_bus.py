"""
Reusable live connector for Egyptian intercity bus operators running the
Laravel one-way/trips booking engine (Super Jet, High Bus).
"""
import datetime
import json
import re
from typing import Dict, List, Tuple
from urllib.parse import urlencode

import httpx
from bs4 import BeautifulSoup


DEFAULT_DURATIONS = {
    ("cairo", "alex"): 165,
    ("alex", "cairo"): 165,
    ("cairo", "sharm"): 390,
    ("sharm", "cairo"): 390,
    ("cairo", "hurghada"): 345,
    ("hurghada", "cairo"): 345,
    ("cairo", "luxor"): 540,
    ("cairo", "aswan"): 720,
    ("cairo", "assiut"): 300,
    ("cairo", "portsaid"): 165,
    ("portsaid", "cairo"): 165,
    ("cairo", "suez"): 120,
    ("cairo", "sokhna"): 135,
    ("cairo", "minya"): 210,
    ("cairo", "sohag"): 390,
    ("cairo", "qena"): 480,
    ("cairo", "marsa_alam"): 540,
    ("cairo", "matrouh"): 360,
    ("cairo", "north_coast"): 240,
}


def parse_arabic_or_en_time(time_str: str) -> str:
    """Convert '12:00 م' or '03:00 AM' or '14:30' into 24h 'HH:MM'."""
    s = time_str.strip()
    m = re.search(r"(\d{1,2}):(\d{2})\s*(AM|PM|ص|م)?", s, re.I)
    if not m:
        return "08:00"
    hour = int(m.group(1))
    minute = int(m.group(2))
    ampm = (m.group(3) or "").upper()
    if ampm in ("PM", "م") and hour < 12:
        hour += 12
    elif ampm in ("AM", "ص") and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}"


def add_minutes_to_time(dep_hhmm: str, mins: int) -> str:
    h, m = map(int, dep_hhmm.split(":"))
    total = (h * 60 + m + mins) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
}


def fetch_laravel_bus_trips(
    operator_id: str,
    base_url: str,
    trips_path: str,
    route_specs: List[Tuple[str, str, str, str, str, str]],
    travel_date: str,
    diagnostics: Dict | None = None,
) -> List[Dict]:
    """
    route_specs: list of (origin_masar_id, dest_masar_id, city_from_id, station_from_id, city_to_id, station_to_id)
    """
    results: List[Dict] = []
    seen_ext_ids = set()
    synced_at = datetime.datetime.now().isoformat(timespec="seconds")
    diag = {"status_codes": {}, "errors": [], "rows_seen": 0, "trip_inputs_found": 0}

    with httpx.Client(follow_redirects=True, timeout=20.0, headers=BROWSER_HEADERS) as client:
        for origin_id, dest_id, c_from, st_from, c_to, st_to in route_specs:
            params = {
                "tripType": "oneway",
                "city_from_id": c_from,
                "city_to_id": c_to,
                "station_from_id": st_from,
                "station_to_id": st_to,
                "go_date": travel_date,
                "back_date": travel_date,
                "seats": "1",
            }
            full_url = f"{base_url}{trips_path}?{urlencode(params)}"
            try:
                resp = client.get(f"{base_url}{trips_path}", params=params)
                code_key = str(resp.status_code)
                diag["status_codes"][code_key] = diag["status_codes"].get(code_key, 0) + 1
                if resp.status_code != 200:
                    if len(diag["errors"]) < 3:
                        diag["errors"].append(f"{origin_id}->{dest_id}: HTTP {resp.status_code}")
                    continue
            except Exception as exc:
                if len(diag["errors"]) < 3:
                    diag["errors"].append(f"{origin_id}->{dest_id}: {type(exc).__name__}: {exc}")
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            trip_inputs = soup.select("input.trip-id")
            diag["trip_inputs_found"] += len(trip_inputs)
            if len(trip_inputs) == 0 and "sample_html" not in diag:
                title_el = soup.find("title")
                diag["sample_len"] = len(resp.text)
                diag["sample_url"] = str(resp.url)[:120]
                diag["sample_title"] = title_el.get_text(" ", strip=True)[:80] if title_el else ""
                body_txt = " ".join(soup.get_text(" ", strip=True).split())
                diag["sample_html"] = body_txt[:240]
            for id_input in trip_inputs:
                ext_id = f"{operator_id}_{id_input.get('value', '').strip()}"
                if not ext_id or ext_id in seen_ext_ids:
                    continue
                row = id_input.find_parent("div", class_="row")
                if not row:
                    continue
                diag["rows_seen"] += 1

                price_input = row.select_one("input.trip-price")
                if not price_input or not price_input.get("value"):
                    continue
                try:
                    price = float(price_input.get("value"))
                except ValueError:
                    continue

                raw_text = row.get_text(" | ", strip=True)
                parts = [p.strip() for p in raw_text.split("|") if p.strip()]

                # Extract departure time
                time_match = re.search(r"\b\d{1,2}:\d{2}\s*(?:AM|PM|ص|م)?\b", raw_text, re.I)
                dep_time = parse_arabic_or_en_time(time_match.group(0)) if time_match else "09:00"
                dur = DEFAULT_DURATIONS.get((origin_id, dest_id), 240)
                arr_time = add_minutes_to_time(dep_time, dur)

                # Extract seats remaining
                seats_match = re.search(r"(?:المتبقي|Remaining)\s*(\d+)", raw_text, re.I)
                seats_avail = int(seats_match.group(1)) if seats_match else 20

                # Extract station & class hints from row tokens
                boarding = parts[1] if len(parts) > 1 else "المحطة الرئيسية"
                dropoff = parts[4] if len(parts) > 4 else "محطة الوصول"
                bus_class = parts[5] if len(parts) > 5 and "اختار" not in parts[5] and "Choose" not in parts[5] else "VIP مكيف"

                seen_ext_ids.add(ext_id)
                results.append(
                    {
                        "operator_id": operator_id,
                        "origin_city_id": origin_id,
                        "dest_city_id": dest_id,
                        "mode": "bus",
                        "departure_time": dep_time,
                        "arrival_time": arr_time,
                        "duration_mins": dur,
                        "price": price,
                        "currency": "EGP",
                        "seat_class_ar": bus_class,
                        "seat_class_en": bus_class,
                        "boarding_point_ar": boarding,
                        "boarding_point_en": boarding,
                        "dropoff_point_ar": dropoff,
                        "dropoff_point_en": dropoff,
                        "amenities_json": json.dumps(["ac", "recline"]),
                        "seats_available": seats_avail,
                        "is_sponsored": 0,
                        "data_source": "live",
                        "external_id": ext_id,
                        "booking_url": full_url,
                        "last_synced_at": synced_at,
                    }
                )
    if diagnostics is not None:
        diagnostics[operator_id] = diag
    return results


def fetch_superjet_live(travel_date: str, diagnostics: Dict | None = None) -> List[Dict]:
    routes = [
        # Cairo -> Alex (Airport=1, AbdelMoneimRiad=5, AdlyMansour=188 -> MoharamBek=7)
        ("cairo", "alex", "19", "1", "20", "7"),
        ("cairo", "alex", "19", "5", "20", "7"),
        ("cairo", "alex", "19", "188", "20", "7"),
        # Alex -> Cairo
        ("alex", "cairo", "20", "7", "19", "5"),
        ("alex", "cairo", "20", "7", "19", "188"),
        # Cairo <-> Sharm (AbdelMoneimRiad=5, AdlyMansour=188 -> Sharm=19)
        ("cairo", "sharm", "19", "5", "25", "19"),
        ("cairo", "sharm", "19", "188", "25", "19"),
        ("sharm", "cairo", "25", "19", "19", "5"),
        # Cairo <-> Hurghada (AbdelMoneimRiad=5, AdlyMansour=188 -> Hurghada=18)
        ("cairo", "hurghada", "19", "5", "24", "18"),
        ("cairo", "hurghada", "19", "188", "24", "18"),
        ("hurghada", "cairo", "24", "18", "19", "5"),
        # Cairo -> Luxor, Assiut, PortSaid, Suez, Sokhna, Sohag, Minya, Qena, Matrouh, NorthCoast
        ("cairo", "luxor", "19", "5", "26", "29"),
        ("cairo", "assiut", "19", "5", "31", "171"),
        ("cairo", "portsaid", "19", "188", "23", "17"),
        ("portsaid", "cairo", "23", "17", "19", "188"),
        ("cairo", "suez", "19", "188", "27", "33"),
        ("cairo", "sokhna", "19", "188", "27", "273"),
        ("cairo", "sohag", "19", "5", "28", "111"),
        ("cairo", "minya", "19", "5", "29", "120"),
        ("cairo", "qena", "19", "5", "30", "125"),
        ("cairo", "matrouh", "19", "5", "22", "16"),
        ("cairo", "north_coast", "19", "5", "21", "14"),
    ]
    return fetch_laravel_bus_trips(
        operator_id="superjet",
        base_url="https://www.superjet-eg.com",
        trips_path="/one-way/trips",
        route_specs=routes,
        travel_date=travel_date,
        diagnostics=diagnostics,
    )


def fetch_highbus_live(travel_date: str, diagnostics: Dict | None = None) -> List[Dict]:
    routes = [
        # Cairo (Ahmed Helmi=12) <-> Hurghada (16), Marsa Alam (19), Sohag (20), Aswan (26)
        ("cairo", "hurghada", "6", "12", "7", "16"),
        ("hurghada", "cairo", "7", "16", "6", "12"),
        ("cairo", "marsa_alam", "6", "12", "10", "19"),
        ("cairo", "sohag", "6", "12", "12", "20"),
        ("cairo", "aswan", "6", "12", "20", "26"),
    ]
    return fetch_laravel_bus_trips(
        operator_id="highjet",
        base_url="https://highbus-eg.com",
        trips_path="/en/one-way/trips",
        route_specs=routes,
        travel_date=travel_date,
        diagnostics=diagnostics,
    )
