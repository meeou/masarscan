"""
Live Blue Bus Connector via Distribusion public connections endpoint
(retailerPartnerNumber=928648, marketingCarrier=BUBS).
Supports live fares, exact stations, fare classes, remaining seats, and direct deep links.
"""
import datetime
import json
from typing import Dict, List, Tuple
from urllib.parse import urlencode

import httpx

# (origin_masar_id, dest_masar_id, dep_distribusion_city, arr_distribusion_city)
BLUEBUS_ROUTES: List[Tuple[str, str, str, str]] = [
    ("cairo", "hurghada", "EGCAI", "EGHRG"),
    ("hurghada", "cairo", "EGHRG", "EGCAI"),
    ("cairo", "sharm", "EGCAI", "EGSSH"),
    ("sharm", "cairo", "EGSSH", "EGCAI"),
    ("cairo", "alex", "EGCAI", "EGALY"),
    ("alex", "cairo", "EGALY", "EGCAI"),
    ("cairo", "dahab", "EGCAI", "EGDBB"),
    ("dahab", "cairo", "EGDBB", "EGCAI"),
    ("cairo", "luxor", "EGCAI", "EGLXR"),
    ("cairo", "aswan", "EGCAI", "EGASW"),
]


def fetch_bluebus_live(travel_date: str) -> List[Dict]:
    results: List[Dict] = []
    seen = set()
    synced_at = datetime.datetime.now().isoformat(timespec="seconds")

    with httpx.Client(timeout=15.0) as client:
        for origin_id, dest_id, dep_code, arr_code in BLUEBUS_ROUTES:
            params = {
                "search_bounds[0][departure_location][type]": "city",
                "search_bounds[0][departure_location][value][]": dep_code,
                "search_bounds[0][arrival_location][type]": "city",
                "search_bounds[0][arrival_location][value][]": arr_code,
                "search_bounds[0][departure_date]": travel_date,
                "search_bounds[0][departure_start_time]": "00:00",
                "search_bounds[0][is_requested]": "true",
                "pax": "1",
                "locale": "en-US",
                "currency": "EGP",
                "retailerPartnerNumber": "928648",
            }
            try:
                r = client.get("https://book.api.distribusion.com/api/connections", params=params)
                if r.status_code != 200:
                    continue
                payload = r.json()
            except Exception:
                continue

            # Build lookup maps from JSON:API included section
            stations_map: Dict[str, str] = {}
            fare_class_map: Dict[str, str] = {}
            segments_map: Dict[str, Dict] = {}
            for inc in payload.get("included", []):
                itype = inc.get("type")
                iid = inc.get("id")
                attrs = inc.get("attributes") or {}
                if itype == "stations" and iid:
                    stations_map[iid] = attrs.get("name") or iid
                elif itype == "fare_classes" and iid:
                    code = attrs.get("code") or iid
                    fare_class_map[code] = attrs.get("name") or code
                elif itype == "segments" and iid:
                    segments_map[iid] = inc

            deep_link = "https://booking.bluebus.com.eg/result?" + urlencode(
                {
                    "departureDate": travel_date,
                    "pax": "1",
                    "departureCity": dep_code,
                    "arrivalCity": arr_code,
                }
            )

            for conn in payload.get("data", []):
                attrs = conn.get("attributes") or {}
                if attrs.get("booked_out"):
                    continue
                raw_price = attrs.get("cheapest_total_adult_price")
                if not raw_price:
                    continue
                price = round(float(raw_price) / 100.0, 2)
                if price <= 0:
                    continue

                ext_id = f"bluebus_{conn.get('id')}"
                if ext_id in seen:
                    continue
                seen.add(ext_id)

                dep_iso = str(attrs.get("departure_time") or "")
                arr_iso = str(attrs.get("arrival_time") or "")
                dep_hhmm = dep_iso[11:16] if len(dep_iso) >= 16 else "08:00"
                arr_hhmm = arr_iso[11:16] if len(arr_iso) >= 16 else "14:00"
                dur_mins = max(30, int((attrs.get("duration") or 18000) // 60))
                seats = int(attrs.get("total_seats_left") or 15)

                fc_code = attrs.get("cheapest_fare_class_code") or ""
                fare_class = fare_class_map.get(fc_code) or "Comfort / Business Class"

                # Resolve boarding & dropoff station names from first/last segment
                board_name = "Blue Bus Station"
                drop_name = "Blue Bus Arrival"
                seg_refs = ((conn.get("relationships") or {}).get("segments") or {}).get("data") or []
                if seg_refs:
                    first_seg = segments_map.get(seg_refs[0].get("id"), {})
                    last_seg = segments_map.get(seg_refs[-1].get("id"), {})
                    dep_st_id = (((first_seg.get("relationships") or {}).get("departure_station") or {}).get("data") or {}).get("id")
                    arr_st_id = (((last_seg.get("relationships") or {}).get("arrival_station") or {}).get("data") or {}).get("id")
                    if dep_st_id and dep_st_id in stations_map:
                        board_name = stations_map[dep_st_id]
                    if arr_st_id and arr_st_id in stations_map:
                        drop_name = stations_map[arr_st_id]

                results.append(
                    {
                        "operator_id": "bluebus",
                        "origin_city_id": origin_id,
                        "dest_city_id": dest_id,
                        "mode": "bus",
                        "departure_time": dep_hhmm,
                        "arrival_time": arr_hhmm,
                        "duration_mins": dur_mins,
                        "price": price,
                        "currency": "EGP",
                        "seat_class_ar": fare_class,
                        "seat_class_en": fare_class,
                        "boarding_point_ar": board_name,
                        "boarding_point_en": board_name,
                        "dropoff_point_ar": drop_name,
                        "dropoff_point_en": drop_name,
                        "amenities_json": json.dumps(["wifi", "ac", "usb", "screen", "recline"]),
                        "seats_available": seats,
                        "is_sponsored": 0,
                        "data_source": "live",
                        "external_id": ext_id,
                        "booking_url": deep_link,
                        "last_synced_at": synced_at,
                    }
                )
    return results
