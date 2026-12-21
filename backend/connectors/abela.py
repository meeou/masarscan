"""
Abela Egypt Sleeper Trains (https://abelatrains.com) — Overnight Luxury Sleeper
connecting Cairo (Bashtil/Giza) <-> Luxor & Aswan with Dinner & Breakfast included.
"""
import datetime
import json
from typing import Dict, List

ABELA_SCHEDULE = [
    ("cairo", "luxor", "86", "19:45", "05:15", 570, 1450, "كابينة نوم مزدوجة (شامل العشاء والإفطار)", "Double Sleeper Cabin (Dinner + Breakfast)", "محطة صعيد مصر (بشتيل) / الجيزة", "Bashtil / Giza Station", "محطة الأقصر", "Luxor Station"),
    ("cairo", "aswan", "86", "19:45", "08:30", 765, 1650, "كابينة نوم مزدوجة (شامل العشاء والإفطار)", "Double Sleeper Cabin (Dinner + Breakfast)", "محطة صعيد مصر (بشتيل) / الجيزة", "Bashtil / Giza Station", "محطة أسوان", "Aswan Station"),
    ("luxor", "cairo", "87", "21:30", "07:00", 570, 1450, "كابينة نوم مزدوجة (شامل العشاء والإفطار)", "Double Sleeper Cabin (Dinner + Breakfast)", "محطة الأقصر", "Luxor Station", "محطة صعيد مصر (بشتيل) / الجيزة", "Bashtil / Giza Station"),
    ("aswan", "cairo", "87", "18:15", "07:00", 765, 1650, "كابينة نوم مزدوجة (شامل العشاء والإفطار)", "Double Sleeper Cabin (Dinner + Breakfast)", "محطة أسوان", "Aswan Station", "محطة صعيد مصر (بشتيل) / الجيزة", "Bashtil / Giza Station"),
]


def get_abela_trips() -> List[Dict]:
    synced_at = datetime.datetime.now().isoformat(timespec="seconds")
    out: List[Dict] = []
    for origin, dest, tno, dep, arr, dur, price, cls_ar, cls_en, b_ar, b_en, d_ar, d_en in ABELA_SCHEDULE:
        out.append(
            {
                "operator_id": "abela",
                "origin_city_id": origin,
                "dest_city_id": dest,
                "mode": "train",
                "departure_time": dep,
                "arrival_time": arr,
                "duration_mins": dur,
                "price": float(price),
                "currency": "EGP",
                "seat_class_ar": f"قطار النوم {tno} • {cls_ar}",
                "seat_class_en": f"Sleeper Train {tno} • {cls_en}",
                "boarding_point_ar": b_ar,
                "boarding_point_en": b_en,
                "dropoff_point_ar": d_ar,
                "dropoff_point_en": d_en,
                "amenities_json": json.dumps(["ac", "snack", "recline", "baggage"]),
                "seats_available": 12,
                "is_sponsored": 0,
                "data_source": "schedule",
                "external_id": f"abela_{tno}_{origin}_{dest}",
                "booking_url": "https://abelatrains.com",
                "last_synced_at": synced_at,
            }
        )
    return out
