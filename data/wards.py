"""Hanoi's wards and communes (phường, xã) since 1 July 2025, when urban districts were abolished.

The ward of a place is looked up from its coordinates in `hanoi_wards.json` (boundaries from
OpenStreetMap, ODbL). `district` stays on every record as the familiar wider area ("Hoàn Kiếm",
"Tây Hồ") that people still use in speech; it groups several wards and is not an address.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

WARDS_PATH = Path(__file__).resolve().parent / "hanoi_wards.json"

AREA_WARDS: Dict[str, List[str]] = {
    "Hoàn Kiếm": ["Hoàn Kiếm", "Cửa Nam"],
    "Ba Đình": ["Ba Đình", "Ngọc Hà", "Giảng Võ"],
    "Tây Hồ": ["Tây Hồ", "Phú Thượng"],
    "Đống Đa": ["Đống Đa", "Kim Liên", "Văn Miếu - Quốc Tử Giám", "Láng", "Ô Chợ Dừa"],
    "Hai Bà Trưng": ["Hai Bà Trưng", "Vĩnh Tuy", "Bạch Mai"],
    "Cầu Giấy": ["Cầu Giấy", "Nghĩa Đô", "Yên Hòa"],
    "Từ Liêm": [
        "Từ Liêm", "Xuân Phương", "Tây Mỗ", "Đại Mỗ", "Xuân Đỉnh", "Đông Ngạc", "Phú Diễn", "Tây Tựu", "Thượng Cát",
    ],
    "Thanh Xuân": ["Thanh Xuân", "Khương Đình", "Phương Liệt"],
    "Hoàng Mai": ["Hoàng Mai", "Tương Mai", "Định Công", "Hoàng Liệt", "Yên Sở", "Lĩnh Nam", "Vĩnh Hưng"],
    "Long Biên": ["Long Biên", "Bồ Đề", "Việt Hưng", "Phúc Lợi"],
    "Hà Đông": ["Hà Đông", "Dương Nội", "Kiến Hưng", "Phú Lương", "Yên Nghĩa"],
}
_AREA_OF_WARD = {ward: area for area, wards in AREA_WARDS.items() for ward in wards}


@lru_cache(maxsize=1)
def load_wards() -> List[Dict[str, Any]]:
    with WARDS_PATH.open("r", encoding="utf-8") as f:
        wards = json.load(f)["wards"]
    for ward in wards:
        points = [point for ring in ward["rings"] for point in ring]
        ward["box"] = (
            min(p[0] for p in points), min(p[1] for p in points),
            max(p[0] for p in points), max(p[1] for p in points),
        )
    return wards


def _inside(lat: float, lon: float, ring: List[List[float]]) -> bool:
    inside = False
    for (lat1, lon1), (lat2, lon2) in zip(ring, ring[1:]):
        if (lat1 > lat) != (lat2 > lat) and lon < (lon2 - lon1) * (lat - lat1) / (lat2 - lat1) + lon1:
            inside = not inside
    return inside


def find_ward(lat: float, lon: float) -> Optional[Dict[str, Any]]:
    """The ward around a point, or None outside Hanoi."""
    for ward in load_wards():
        south, west, north, east = ward["box"]
        if south <= lat <= north and west <= lon <= east and any(_inside(lat, lon, r) for r in ward["rings"]):
            return ward
    return None


def short_name(ward: str) -> str:
    return ward.split(" ", 1)[1]


def familiar_area(ward: str, lon: float) -> str:
    name = short_name(ward)
    if name == "Hồng Hà":  # the river bank along three former districts
        return "Tây Hồ" if lon < 105.842 else "Hoàn Kiếm" if lon < 105.8615 else "Hai Bà Trưng"
    return _AREA_OF_WARD.get(name, name)


def address_in_ward(address: str, ward: str) -> str:
    """The street part of an address followed by the current ward and the city."""
    parts = [part.strip() for part in address.split(",") if part.strip()]
    while parts and (
        parts[-1] in ("Hà Nội", "Trung tâm Hà Nội", *AREA_WARDS) or parts[-1].startswith(("Phường ", "Xã ", "Quận "))
    ):
        parts.pop()
    return ", ".join([*parts, ward, "Hà Nội"])


def place_fields(poi: Dict[str, Any]) -> Dict[str, str]:
    """`ward`, `district` and `address` that follow from the position; empty outside Hanoi."""
    found = find_ward(poi["lat"], poi["lon"])
    if not found:
        return {}
    return {
        "ward": found["name"],
        "district": familiar_area(found["name"], poi["lon"]),
        "address": address_in_ward(poi.get("address") or "", found["name"]),
    }


def in_area(poi: Dict[str, Any], area: str) -> bool:
    """`area` is a ward ("Phường Cửa Nam"), a familiar area ("Hoàn Kiếm") or "all"."""
    return area == "all" or area in (poi.get("ward"), poi.get("district"))
