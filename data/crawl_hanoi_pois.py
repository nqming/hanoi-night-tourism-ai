from __future__ import annotations

import csv
import datetime as dt
import json
import math
import re
import shutil
import sys
import time
import unicodedata
import urllib.parse
import zlib
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data.curated_hanoi_night import CURATED_HANOI_POIS
from data.place_hours import PLACE_HOURS
from data.osm_picks import OSM_PICKS, OSM_SKIP
from data.wards import address_in_ward, familiar_area, find_ward, place_fields
from ml.features import strip_accents

OUTPUT_DIR = ROOT_DIR / "data" / "processed"
JSON_PATH = OUTPUT_DIR / "hanoi_pois.json"
CSV_PATH = OUTPUT_DIR / "hanoi_pois.csv"
REPORT_PATH = OUTPUT_DIR / "crawl_report.json"

USER_AGENT = "HanoiNightTourismAI/1.0 (Student Research Project - 65TTNT)"

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

# The former urban districts, from Hà Đông to Long Biên (south, west, north, east)
HANOI_BBOX = (20.930, 105.700, 21.120, 105.940)

CATEGORY_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "heritage_night": {"open": 8.0, "close": 21.5, "cost": 100000, "duration": 65, "indoor": False},
    "culture_art": {"open": 9.0, "close": 21.0, "cost": 120000, "duration": 70, "indoor": True},
    "walking_market": {"open": 17.5, "close": 23.0, "cost": 80000, "duration": 65, "indoor": False},
    "night_food": {"open": 10.0, "close": 23.0, "cost": 110000, "duration": 55, "indoor": True},
    "nightlife_cafe": {"open": 16.0, "close": 24.5, "cost": 140000, "duration": 75, "indoor": True},
    "scenic_view": {"open": 6.0, "close": 23.0, "cost": 50000, "duration": 50, "indoor": False},
    "daytime_heritage": {"open": 8.0, "close": 17.5, "cost": 40000, "duration": 70, "indoor": True},
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# Words that say what a place is, not which one: "Nhà hàng Yumi" and "Yumi" are the same place
_GENERIC_WORDS = re.compile(
    r"\b(?:nha hang|cua hang|quan an|quan bar|quan pub|quan beer|quan bia|quan|tiem|ca phe|cafe|coffee|restaurant|the"
    r"|rap chieu phim|rap phim|cinemas?|co so \d+)\b"
)


def name_key(name: str) -> str:
    """A name reduced to what tells places apart: no accents, punctuation or generic words."""
    plain = re.sub(r"[^a-z0-9]+", " ", strip_accents(name).lower()).strip()
    return " ".join(_GENERIC_WORDS.sub(" ", plain).split()) or plain


_DAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
_DAY = "(?:" + "|".join(_DAYS) + ")"
_SHIFT_PATTERN = r"\d{1,2}:\d{2}\s*[-–]\s*\d{1,2}:\d{2}"
_SHIFT = re.compile(r"(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})")
_HOURS_RULE = re.compile(
    rf"((?:{_DAY}(?:\s*[-–,]\s*{_DAY})*)?)\s*({_SHIFT_PATTERN}(?:\s*,\s*{_SHIFT_PATTERN})*)"
)


def _count_days(spec: str) -> int:
    """Number of weekdays covered by an OSM day list such as 'Mo-Th,Su' (empty means daily)."""
    if not spec:
        return 7
    total = 0
    for part in spec.split(","):
        names = re.findall(_DAY, part)
        first, last = _DAYS.index(names[0]), _DAYS.index(names[-1])
        total += (last - first) % 7 + 1
    return total


def parse_opening_hours(raw_oh: Optional[str], default_open: float, default_close: float) -> Tuple[float, float]:
    """Parse common OSM opening_hours formats (e.g., '08:00-22:00', '17:00-02:00', '24/7')."""
    if not raw_oh:
        return default_open, default_close
    cleaned = raw_oh.strip()
    if "24/7" in cleaned:
        return 0.0, 24.0
    # Each rule is an optional day list followed by one or more shifts,
    # e.g. "Mo-Fr 11:00-14:00,17:30-22:00; Sa 17:30-23:00"
    best_days, best_shifts = 0, []
    for days, shifts in _HOURS_RULE.findall(cleaned):
        n_days = _count_days(days)
        if n_days > best_days:
            best_days, best_shifts = n_days, _SHIFT.findall(shifts)
    if not best_shifts:
        return default_open, default_close

    def to_window(shift: Tuple[str, ...]) -> Tuple[float, float]:
        h1, m1, h2, m2 = map(int, shift)
        open_h = round(h1 + m1 / 60.0, 2)
        close_h = round(h2 + m2 / 60.0, 2)
        if close_h <= open_h:
            close_h += 24.0  # Overnight wrap-around (e.g., 18:00-02:00 -> 18.0 to 26.0)
        if close_h > 30.0:
            close_h = 26.0
        return open_h, close_h

    # A POI stores a single window: for split shifts keep the evening one, which is what a
    # night-tourism planner needs, otherwise the longest.
    return max(
        map(to_window, best_shifts),
        key=lambda w: (max(0.0, w[1] - max(w[0], 18.0)), w[1] - w[0]),
    )


def map_osm_category(tags: Dict[str, str], name: str) -> Optional[str]:
    tourism = tags.get("tourism", "")
    amenity = tags.get("amenity", "")
    historic = tags.get("historic", "")
    leisure = tags.get("leisure", "")
    lower_name = name.lower()

    if amenity in ("bar", "pub", "nightclub", "biergarten"):
        return "nightlife_cafe"
    if amenity in ("cafe", "ice_cream"):
        return "nightlife_cafe"
    if amenity in ("theatre", "arts_centre", "cinema") or tourism == "gallery":
        return "culture_art"
    if amenity == "marketplace" or "chợ đêm" in lower_name or "night market" in lower_name:
        return "walking_market"
    if tourism == "viewpoint" or leisure == "park":
        return "scenic_view"
    if amenity in ("restaurant", "fast_food"):
        return "night_food"
    if tourism == "museum":
        return "daytime_heritage"
    if tourism in ("attraction", "artwork") or historic in ("monument", "memorial", "citadel", "temple"):
        if any(k in lower_name for k in ("hồ", "lake", "cầu", "bridge", "quảng trường", "square")):
            return "scenic_view"
        if any(k in lower_name for k in ("bảo tàng", "museum")):
            return "daytime_heritage"
        return "heritage_night"
    return None


def fetch_wikipedia_summary(title: str, lang: str = "vi") -> Optional[str]:
    """Fetch a clean short summary from Wikipedia REST API."""
    if not title:
        return None
    encoded = urllib.parse.quote(title.replace(" ", "_"), safe="")
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded}"
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=8)
        if resp.status_code == 200:
            extract = resp.json().get("extract", "").strip()
            if len(extract) > 40:
                # Keep concise 1-2 sentences (<= 340 chars)
                if len(extract) > 340:
                    cut = extract[:340].rsplit(".", 1)[0]
                    return (cut + ".") if len(cut) > 60 else extract[:337] + "..."
                return extract
    except Exception:
        return None
    return None


def enrich_curated_with_wikipedia(pois: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """Enrich curated POIs with live Wikipedia VI/EN excerpts when available."""
    enriched_count = 0
    seen_wiki_cache: Dict[Tuple[str, str], Optional[str]] = {}
    results: List[Dict[str, Any]] = []

    for poi in pois:
        item = dict(poi)
        wiki_vi = item.pop("wiki_title_vi", None)
        wiki_en = item.pop("wiki_title_en", None)

        if wiki_vi:
            key = ("vi", wiki_vi)
            if key not in seen_wiki_cache:
                seen_wiki_cache[key] = fetch_wikipedia_summary(wiki_vi, "vi")
                time.sleep(0.08)
            summary = seen_wiki_cache[key]
            if summary:
                item["wiki_excerpt_vi"] = summary
                enriched_count += 1
        if wiki_en:
            key = ("en", wiki_en)
            if key not in seen_wiki_cache:
                seen_wiki_cache[key] = fetch_wikipedia_summary(wiki_en, "en")
                time.sleep(0.08)
            summary = seen_wiki_cache[key]
            if summary:
                item["wiki_excerpt_en"] = summary

        results.append(item)

    return results, enriched_count


def query_overpass_hanoi() -> List[Dict[str, Any]]:
    """The hand-picked places by id, plus every place to eat or drink with known opening hours."""
    box = ",".join(map(str, HANOI_BBOX))
    picks = "".join(
        f"{kind}(id:{','.join(ref.split('/')[1] for ref in OSM_PICKS if ref.startswith(kind))});"
        for kind in ("node", "way", "relation")
    )
    kinds = "restaurant|cafe|fast_food|ice_cream|bar|pub|nightclub|biergarten"
    query = f'''
    [out:json][timeout:60];
    ({picks} nwr["amenity"~"^({kinds})$"]["name"]["opening_hours"]({box}););
    out center tags;
    '''
    for endpoint in OVERPASS_ENDPOINTS:
        try:
            print(f"[Crawler] Querying Overpass API: {endpoint} ...")
            resp = requests.post(endpoint, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=70)
            if resp.status_code != 200:
                print(f"[Crawler] Overpass HTTP {resp.status_code} from {endpoint}")
                continue
            payload = resp.json()
            elements = payload.get("elements", [])
            if payload.get("remark"):  # the server stopped early: the list is not complete
                print(f"[Crawler] Overpass: {payload['remark']}")
            elif elements:
                print(f"[Crawler] Received {len(elements)} raw OSM elements from {endpoint}")
                return elements
        except Exception as exc:
            print(f"[Crawler] Overpass error ({endpoint}): {exc}")
    return []


_CUISINE_VI = {
    "vietnamese": "món Việt", "hanoian": "món Hà Nội", "regional": "món địa phương", "local": "món địa phương",
    "coffee_shop": "cà phê", "coffee": "cà phê", "cafe": "cà phê", "tea": "trà", "tea_shop": "trà",
    "bubble_tea": "trà sữa", "smoothies": "sinh tố", "sandwich": "bánh mì kẹp", "breakfast": "đồ ăn sáng",
    "burger": "burger", "american": "món Mỹ", "asian": "món Á", "chicken": "gà", "fried_chicken": "gà rán",
    "diner": "món ăn nhanh", "fast_food": "món ăn nhanh", "grill": "đồ nướng", "barbecue": "đồ nướng",
    "korean": "món Hàn", "japanese": "món Nhật", "sushi": "sushi", "indian": "món Ấn", "german": "món Đức",
    "lao": "món Lào", "international": "món quốc tế", "pizza": "pizza", "italian_pizza": "pizza Ý",
    "ice_cream": "kem", "cake": "bánh ngọt", "dessert": "món tráng miệng", "deli": "đồ nguội", "seafood": "hải sản",
    "fish": "cá", "noodle": "mì, bún, phở", "noodles": "mì, bún, phở", "buffet": "buffet", "hotpot": "lẩu",
    "salad": "salad", "meat": "món thịt", "pork": "món thịt lợn", "fine_dining": "món ăn cao cấp",
    "fish_and_chips": "cá và khoai tây chiên", "hot_dog": "hot dog", "hotdog": "hot dog", "bagel": "bagel",
    "kebab": "kebab", "steak_house": "bít tết", "soup": "súp", "sausage": "xúc xích", "yauot": "sữa chua",
}


def tidy_osm_poi(poi: Dict[str, Any]) -> Dict[str, Any]:
    """Correct the estimates that are plainly wrong for some kinds of OSM places.

    Only touches values OSM does not provide. Applying it twice changes nothing, so it also works on
    records that are already stored.
    """
    p = dict(poi)
    if p.get("reviewed"):  # chosen by hand in osm_picks.py, with its own values
        return p
    kinds = set(p["tags"])
    name = p["name"].lower()
    vi, en = p["description_vi"], p["description_en"]

    if not p.get("osm_opening_hours"):
        monument = kinds & {"artwork", "memorial", "monument"}
        if p["category"] in ("heritage_night", "scenic_view") and (monument or "attraction" in kinds):
            # Statues, plaques and zoo enclosures: worth finding on the map, not worth planning a night around
            p["suggest"] = False
            p["duration_min"] = 20
            if monument:
                p["avg_cost_vnd"] = 0
            elif p["category"] == "heritage_night":
                p["avg_cost_vnd"] = 30_000
        elif "marketplace" in kinds and "hoa" in name.split():
            p["open_hour"], p["close_hour"] = 22.5, 29.0  # wholesale flower markets trade overnight
        elif "marketplace" in kinds and "đêm" not in name:
            p["open_hour"], p["close_hour"], p["is_night_economy"] = 6.0, 18.0, False
            p["tags"] = [t for t in p["tags"] if t not in ("kinh tế đêm", "night economy")]
            vi = vi.replace("không gian chợ đêm, mua sắm và dạo phố", "chợ dân sinh")
            en = en.replace("lively market and pedestrian shopping area", "local daytime market")
        elif "cinema" in kinds:
            p["close_hour"] = 23.5

    if "cinema" in kinds:
        vi = vi.replace("không gian văn hóa, triển lãm và nghệ thuật biểu diễn", "rạp chiếu phim")
        en = en.replace("cultural arts center, gallery, or performance venue", "cinema")
    closing = f"{int(p['close_hour'] % 24):02d}:{int(p['close_hour'] % 1 * 60):02d}"
    if p["is_night_economy"]:
        vi = re.sub(r"hoạt động đến \d\d:\d\d", f"hoạt động đến {closing}", vi)
        en = re.sub(r"open into the evening until \d\d:\d\d", f"open into the evening until {closing}", en)
    else:
        vi = re.sub(r"hoạt động đến \d\d:\d\d", "thích hợp tham quan khung giờ ban ngày", vi)
        en = re.sub(r"open into the evening until \d\d:\d\d", "ideal for a daytime visit", en)

    def cuisine_vi(match: re.Match[str]) -> str:
        dishes = [_CUISINE_VI.get(c, c.replace("_", " ")) for c in match[1].split(", ")]
        return f", chuyên {', '.join(dict.fromkeys(dishes))} tại"

    vi = re.sub(r" chuyên phục vụ món (.+?) tại(?= phường| xã)", cuisine_vi, vi)
    en = re.sub(r"(?<= specializing in )(.+?)(?= in )", lambda m: m[1].replace("_", " "), en)
    p["description_vi"], p["description_en"] = vi, en.replace(" is a evening", " is an evening")
    return p


def estimate_osm_poi_fields(
    elem: Dict[str, Any], idx: int
) -> Optional[Dict[str, Any]]:
    tags = elem.get("tags", {})
    # OSM mixes composed and decomposed accents; keep one form so text comparison works
    name = unicodedata.normalize("NFC", tags.get("name") or tags.get("name:vi") or "").strip()
    if not name or len(name) < 3:
        return None

    lat = elem.get("lat") or (elem.get("center") or {}).get("lat")
    lon = elem.get("lon") or (elem.get("center") or {}).get("lon")
    if lat is None or lon is None:
        return None
    lat, lon = float(lat), float(lon)
    if not (HANOI_BBOX[0] <= lat <= HANOI_BBOX[2] and HANOI_BBOX[1] <= lon <= HANOI_BBOX[3]):
        return None

    category = map_osm_category(tags, name)
    if not category:
        return None

    defaults = CATEGORY_DEFAULTS[category]
    open_h, close_h = parse_opening_hours(tags.get("opening_hours"), defaults["open"], defaults["close"])

    # Deterministic slight variation for the estimated cost, which OSM does not provide
    # (crc32, because built-in hash() of a string changes on every Python run)
    seed_val = zlib.crc32(f"{name}_{lat:.4f}".encode("utf-8")) % 100
    cuisine = tags.get("cuisine", "")
    found = find_ward(lat, lon)
    if not found:
        return None
    ward = found["name"]
    ward_vi = ward[0].lower() + ward[1:]
    district = familiar_area(ward, lon)
    is_night = close_h >= 20.5 or open_h >= 17.0

    # Refine category for daytime museums vs night attractions
    if category == "heritage_night" and not is_night:
        category = "daytime_heritage"

    # Realistic pricing in VND by category & venue hints
    base_cost = defaults["cost"]
    if category == "night_food":
        if any(k in name.lower() for k in ("phở", "bún", "miến", "bánh mì", "xôi", "cháo", "chè", "bánh cuốn")):
            base_cost = 35000 + (seed_val % 4) * 5000
        elif any(k in cuisine.lower() for k in ("vietnamese", "noodle", "pho", "bun", "street")):
            base_cost = 45000 + (seed_val % 5) * 10000
        elif any(k in f"{cuisine} {name}".lower() for k in ("buffet", "bbq", "nướng", "barbecue", "korean", "hotpot", "lẩu")):
            base_cost = 200000 + (seed_val % 4) * 30000
        elif any(k in cuisine.lower() for k in ("french", "japanese", "steak", "fine")):
            base_cost = 250000 + (seed_val % 4) * 50000
        else:
            base_cost = 75000 + (seed_val % 6) * 20000
        if not tags.get("opening_hours") and seed_val % 4 == 0:
            close_h = 25.5  # Some food venues stay open past midnight (01:30)
            is_night = True
    elif category == "nightlife_cafe":
        if tags.get("amenity") in ("bar", "pub", "nightclub", "biergarten"):
            base_cost = 150000 + (seed_val % 5) * 35000
            if not tags.get("opening_hours"):
                open_h, close_h = 17.5, 26.0
                is_night = True
        else:
            base_cost = 40000 + (seed_val % 4) * 10000
            if not tags.get("opening_hours"):
                open_h, close_h = 7.5, (25.0 if seed_val % 5 == 0 else 22.5)
                is_night = True


    street = tags.get("addr:street", "")
    housenumber = tags.get("addr:housenumber", "")
    address = address_in_ward(f"{housenumber} {street}" if street else "", ward)
    name_en = (tags.get("name:en") or name).strip()

    # Build rich bilingual descriptions from OSM tags
    cat_vi_map = {
        "heritage_night": "điểm di tích và trải nghiệm văn hóa buổi tối",
        "daytime_heritage": "bảo tàng và di tích lịch sử tham quan ban ngày",
        "culture_art": "không gian văn hóa, triển lãm và nghệ thuật biểu diễn",
        "walking_market": "không gian chợ đêm, mua sắm và dạo phố",
        "night_food": "địa điểm ẩm thực đặc trưng phục vụ buổi tối",
        "nightlife_cafe": "không gian cà phê, giải trí hoặc bar về đêm",
        "scenic_view": "điểm ngắm cảnh và không gian công cộng đặc trưng",
    }
    cat_en_map = {
        "heritage_night": "evening heritage landmark and cultural attraction",
        "daytime_heritage": "daytime museum and historical heritage site",
        "culture_art": "cultural arts center, gallery, or performance venue",
        "walking_market": "lively market and pedestrian shopping area",
        "night_food": "local dining and evening culinary destination",
        "nightlife_cafe": "evening cafe, live-music spot, or nightlife venue",
        "scenic_view": "scenic viewpoint and public urban promenade",
    }

    cuisine_note_vi = f" chuyên phục vụ món {cuisine.replace(';', ', ')}" if cuisine else ""
    cuisine_note_en = f" specializing in {cuisine.replace(';', ', ')}" if cuisine else ""
    night_note_vi = (
        f" hoạt động đến {int(close_h % 24):02d}:{int((close_h % 1) * 60):02d}"
        if is_night
        else " thích hợp tham quan khung giờ ban ngày"
    )
    night_note_en = (
        f" open into the evening until {int(close_h % 24):02d}:{int((close_h % 1) * 60):02d}"
        if is_night
        else " ideal for daytime cultural exploration"
    )

    desc_vi = (
        f"{name} là {cat_vi_map[category]}{cuisine_note_vi} tại {ward_vi}, Hà Nội,{night_note_vi}."
    )
    desc_en = (
        f"{name_en} is a {cat_en_map[category]}{cuisine_note_en} in {found['name_en']}, Hanoi,{night_note_en}."
    )

    tag_list = [category, district.lower()]
    if is_night:
        tag_list.extend(["kinh tế đêm", "night economy"])
    if cuisine:
        tag_list.extend([c.strip().lower() for c in cuisine.split(";")[:3] if c.strip()])
    for k in ("tourism", "amenity", "historic"):
        if tags.get(k):
            tag_list.append(tags[k].lower())

    return tidy_osm_poi({
        "id": f"osm_{elem.get('type', 'n')[0]}_{elem.get('id', idx)}",
        "name": name,
        "name_en": name_en,
        "category": category,
        "ward": ward,
        "district": district,
        "address": address,
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "open_hour": open_h,
        "close_hour": close_h,
        "is_night_economy": is_night,
        "avg_cost_vnd": int(base_cost),
        "duration_min": int(defaults["duration"]),
        "rating": None,  # OSM has no reviews; never invent them
        "review_count": None,
        "indoor": bool(defaults["indoor"]),
        "tags": list(dict.fromkeys(tag_list)),
        "description_vi": desc_vi,
        "description_en": desc_en,
        "osm_opening_hours": tags.get("opening_hours", ""),
        "source": "osm",
    })


def picked_poi(elem: Dict[str, Any], pick: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Record of a place listed in osm_picks.py: position and hours from OSM, the rest from the list."""
    tags = elem["tags"]
    center = elem.get("center") or elem
    lat, lon = float(center["lat"]), float(center["lon"])
    found = find_ward(lat, lon)
    if not found:
        return None
    name = unicodedata.normalize("NFC", pick.get("name") or tags["name"]).strip()
    raw_hours = tags.get("opening_hours", "")
    open_h, close_h = parse_opening_hours(raw_hours, *pick.get("hours", (8.0, 17.0)))
    district = familiar_area(found["name"], lon)
    is_night = close_h >= 20.5
    street = f"{tags.get('addr:housenumber', '')} {tags['addr:street']}" if tags.get("addr:street") else ""
    kinds = [tags[k].lower() for k in ("tourism", "amenity", "historic", "leisure", "shop") if tags.get(k)]
    return {
        "id": f"osm_{elem['type'][0]}_{elem['id']}",
        "name": name,
        "name_en": pick.get("name_en") or tags.get("name:en") or name,
        "category": pick["category"],
        "ward": found["name"],
        "district": district,
        "address": address_in_ward(street, found["name"]),
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "open_hour": open_h,
        "close_hour": close_h,
        "is_night_economy": is_night,
        "avg_cost_vnd": pick["cost"],
        "duration_min": pick["duration"],
        "rating": None,
        "review_count": None,
        "indoor": pick["indoor"],
        "tags": list(dict.fromkeys(
            [pick["category"], district.lower(), *(["kinh tế đêm", "night economy"] if is_night else []), *kinds]
        )),
        "description_vi": pick["vi"],
        "description_en": pick["en"],
        "osm_opening_hours": raw_hours,
        "source": "osm",
        "reviewed": True,
        "wikipedia": tags.get("wikipedia", ""),
    }


# Mapping classes at a university left many invented places in these wards
_UNRELIABLE_WARDS = ("Phường Đông Ngạc", "Phường Tây Tựu", "Phường Thượng Cát", "Phường Phú Diễn")
_NOT_A_PLACE_NAME = re.compile(r"nhom ?\d|^\W*\d+\W*$|^(?:quan bia|nha hang|quan an|ca phe|cafe|tra da|cafe bar)$|sneaker|san go")


def is_reliable_venue(poi: Dict[str, Any], tags: Dict[str, str]) -> bool:
    """Whether an OSM place to eat or drink is known well enough to be suggested for an evening."""
    raw_hours = tags.get("opening_hours", "")
    hours_known = parse_opening_hours(raw_hours, -1.0, -1.0) != (-1.0, -1.0) and "24/7" not in raw_hours
    return (
        hours_known
        and poi["close_hour"] >= 21.5
        and poi["close_hour"] - poi["open_hour"] <= 19
        and not (tags.get("brand") or tags.get("brand:wikidata"))  # chains say little about Hanoi
        and bool(tags.get("addr:street") or tags.get("website") or tags.get("phone"))
        and poi["ward"] not in _UNRELIABLE_WARDS
        and not _NOT_A_PLACE_NAME.search(re.sub(r"[&]", " ", strip_accents(poi["name"]).lower()).replace("  ", " "))
    )


def is_duplicate(poi: Dict[str, Any], others: List[Dict[str, Any]]) -> bool:
    """Same id, same name anywhere, or one name inside the other within 100 m."""
    key = name_key(poi["name"])
    for other in others:
        other_key = name_key(other["name"])
        if poi["id"] == other["id"] or key == other_key:
            return True
        contained = f" {key} " in f" {other_key} " or f" {other_key} " in f" {key} "
        if contained and haversine_km(poi["lat"], poi["lon"], other["lat"], other["lon"]) < 0.1:
            return True
    return False


def new_osm_pois(
    known: List[Dict[str, Any]], elements: List[Dict[str, Any]], max_food: int = 12, max_cafes: int = 6
) -> Iterator[Dict[str, Any]]:
    """OSM places that are not in `known` yet: the hand-picked ones, then reliable places to eat or drink."""
    known = list(known)
    for elem in elements:
        pick = OSM_PICKS.get(f"{elem['type']}/{elem['id']}")
        poi = picked_poi(elem, pick) if pick else None
        if poi and not is_duplicate(poi, known):
            known.append(poi)
            yield poi

    def richness(elem: Dict[str, Any]) -> int:
        weights = {"website": 2, "name:en": 2, "cuisine": 2, "check_date": 2, "phone": 1, "addr:housenumber": 1, "outdoor_seating": 1}
        return sum(weight for tag, weight in weights.items() if tag in elem["tags"])

    def is_bar(elem: Dict[str, Any]) -> bool:
        return elem["tags"].get("amenity") in ("bar", "pub", "nightclub", "biergarten")

    per_area: Dict[Tuple[str, str], int] = {}
    for idx, elem in enumerate(sorted(elements, key=richness, reverse=True)):
        if f"{elem['type']}/{elem['id']}" in (*OSM_PICKS, *OSM_SKIP):
            continue
        poi = estimate_osm_poi_fields(elem, idx)
        if not poi or poi["category"] not in ("night_food", "nightlife_cafe") or not is_reliable_venue(poi, elem["tags"]):
            continue
        # Bars are few and made for the evening: take them all. Cafés and restaurants are spread over the city.
        limit = 999 if is_bar(elem) else max_food if poi["category"] == "night_food" else max_cafes
        area = (poi["category"] + str(is_bar(elem)), poi["district"])
        if per_area.get(area, 0) < limit and not is_duplicate(poi, known):
            per_area[area] = per_area.get(area, 0) + 1
            known.append(poi)
            yield poi


def load_stored_pois() -> List[Dict[str, Any]]:
    if not JSON_PATH.exists():
        return []
    with JSON_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def refresh_curated(stored: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """Stored places with the current values of the curated list; new curated places come first."""
    by_id = {p["id"]: p for p in stored}
    missing = [p for p in CURATED_HANOI_POIS if p["id"] not in by_id]
    enriched, _ = enrich_curated_with_wikipedia(missing)
    current = {p["id"]: {k: v for k, v in p.items() if not k.startswith("wiki_title")} for p in CURATED_HANOI_POIS}
    refreshed = [{**p, **current.get(p["id"], {})} for p in stored]
    merged = enriched + refreshed
    return merged, sum(1 for p in merged if p.get("wiki_excerpt_vi"))


def save_outputs(pois: List[Dict[str, Any]], wiki_enriched: int, raw_osm_count: int) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pois = [{**p, **place_fields(p), **PLACE_HOURS.get(p["id"], {})} for p in pois]
    if JSON_PATH.exists():
        shutil.copy2(JSON_PATH, JSON_PATH.with_suffix(".json.bak"))
    tmp_path = JSON_PATH.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(pois, f, ensure_ascii=False, indent=2)
    tmp_path.replace(JSON_PATH)

    csv_fields = [
        "id",
        "name",
        "name_en",
        "category",
        "ward",
        "district",
        "address",
        "lat",
        "lon",
        "open_hour",
        "close_hour",
        "weekly_hours",
        "osm_opening_hours",
        "is_night_economy",
        "avg_cost_vnd",
        "duration_min",
        "rating",
        "review_count",
        "indoor",
        "tags",
        "description_vi",
        "description_en",
        "suggest",
        "source",
    ]
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for p in pois:
            row = {k: p.get(k, "") for k in csv_fields}
            row["suggest"] = p.get("suggest", True)
            row["tags"] = "|".join(p.get("tags", []))
            writer.writerow(row)

    by_category: Dict[str, int] = {}
    by_district: Dict[str, int] = {}
    by_ward: Dict[str, int] = {}
    night_count = 0
    for p in pois:
        by_category[p["category"]] = by_category.get(p["category"], 0) + 1
        by_district[p["district"]] = by_district.get(p["district"], 0) + 1
        by_ward[p["ward"]] = by_ward.get(p["ward"], 0) + 1
        if p.get("is_night_economy"):
            night_count += 1

    report = {
        "crawled_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_pois": len(pois),
        "curated_flagship_pois": len(CURATED_HANOI_POIS),
        "raw_osm_elements_fetched": raw_osm_count,
        "osm_pois_added": sum(1 for p in pois if p.get("source") == "osm"),
        "admin_pois_kept": sum(1 for p in pois if p.get("source") == "admin_created"),
        "wikipedia_enriched_pois": wiki_enriched,
        "night_economy_pois": night_count,
        "daytime_only_pois": len(pois) - night_count,
        "by_category": by_category,
        "by_ward": by_ward,
        "by_district": by_district,
    }
    with REPORT_PATH.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("\n=== Crawl Summary ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def run_crawl() -> List[Dict[str, Any]]:
    """Add what is new to the stored dataset. Places already there, admin ones included, are kept."""
    print("[Crawler] Step 1/3: Loading the stored places and the curated list...")
    pois, _ = refresh_curated(load_stored_pois())

    print("[Crawler] Step 2/3: Querying OpenStreetMap...")
    elements = query_overpass_hanoi()
    if not elements:
        raise RuntimeError("Overpass API returned no data; keeping the existing dataset untouched. Try again later.")

    print("[Crawler] Step 3/3: Adding new places...")
    added = list(new_osm_pois(pois, elements))
    for poi in added:
        lang, _, title = poi.pop("wikipedia", "").partition(":")
        excerpt = fetch_wikipedia_summary(title, lang) if lang in ("vi", "en") else None
        if excerpt:
            poi[f"wiki_excerpt_{lang}"] = excerpt
            time.sleep(0.1)
    print(f"[Crawler] {len(added)} new places")
    pois += added
    save_outputs(pois, sum(1 for p in pois if p.get("wiki_excerpt_vi")), len(elements))
    return pois


if __name__ == "__main__":
    try:
        run_crawl()
    except RuntimeError as exc:
        sys.exit(f"[Crawler] ERROR: {exc}")
