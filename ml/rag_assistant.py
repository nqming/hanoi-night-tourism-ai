from __future__ import annotations

import datetime as dt
import re
import unicodedata
from functools import lru_cache
from typing import Any, Dict, Iterator, List, Optional, Tuple

from data.opening_days import Week, holiday_on, on_date, with_week
from data.wards import in_area, load_wards, short_name
from ml import claude_writer
from ml.features import strip_accents
from ml.inference import ContrastiveRecommender, poi_open_overlap
from ml.optimizer import format_hour

_HANOI_TZ = dt.timezone(dt.timedelta(hours=7))

# Vietnamese typed without accents; none of these are English words
_VI_WORDS_WITHOUT_ACCENTS = set(
    "o dau quan toi nao khong nay gi cho di muon duoc gan ngon uong mon dem khuya sau xem choi re nguoi tien ban".split()
)


def detect_language(message: str) -> str:
    vi_chars = "ăâđêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ"
    lower = message.lower()
    if any(ch in lower for ch in vi_chars):
        return "vi"
    vi_words = (
        "ha noi",
        "pho co",
        "kinh te dem",
        "an dem",
        "an gi",
        "di an",
        "du lich",
        "lich trinh",
        "goi y",
        "ho guom",
        "sau 0h",
        "tai chinh",
    )
    if any(w in lower for w in vi_words):
        return "vi"
    return "vi" if len(_VI_WORDS_WITHOUT_ACCENTS.intersection(re.findall(r"\w+", lower))) >= 2 else "en"


# Vietnamese keywords whose accent-stripped form is a different common word
# (cháo/chào, đền/đến, mưa/mua, phở/phố, ...). They only match with their accents.
_AMBIGUOUS_WITHOUT_ACCENTS = {
    "cháo", "chè", "mì", "lẩu", "đói", "phở", "đền", "chùa", "mưa", "tuồng", "bé",
    "rẻ", "cơm", "ốc",
}


def _keyword_pattern(*keywords: str) -> re.Pattern[str]:
    """Whole-word matcher for keywords, also accepting Vietnamese typed without accents.

    The accent-free variant is matched against the original message, so it only ever hits words
    the user really typed without accents ("cháo" is never confused with "chào").
    """
    variants = set(keywords)
    variants.update(strip_accents(k) for k in keywords if k not in _AMBIGUOUS_WITHOUT_ACCENTS)
    ordered = sorted((re.escape(v) for v in variants), key=len, reverse=True)
    return re.compile(rf"(?<!\w)(?:{'|'.join(ordered)})(?:s|es|ing)?(?!\w)")


_EVENING_HINT = _keyword_pattern("tối", "tối nay", "đêm", "khuya", "night", "evening", "tonight")
_AFTERNOON_HINT = _keyword_pattern("chiều", "afternoon")
_MORNING_HINT = _keyword_pattern("ăn sáng", "buổi sáng", "sáng mai", "sáng nay", "breakfast", "morning")
_MORNING_VISIT = re.compile(
    r"(?<!\w)(?:(?:buổi|mỗi|vào|mở) sáng|sáng (?:mai|nay|thứ|chủ|cn|t[2-7])|(?:buoi|vao) sang|sang (?:mai|thu)|morning)(?!\w)"
)
# "toi" alone is usually "tôi" (I), so only count it in unambiguous phrases
_EVENING_HINT_ASCII = re.compile(r"(?<!\w)(?:toi nay|buoi toi|an toi)(?!\w)")

_NOW = _keyword_pattern("bây giờ", "ngay lúc này", "lúc này", "giờ này", "hiện tại", "right now", "now")

_PERIODS = {
    "am": "am",
    "a.m": "am",
    "pm": "pm",
    "p.m": "pm",
    "sáng": "morning",
    "sang": "morning",
    "trưa": "noon",
    "trua": "noon",
    "chiều": "afternoon",
    "chieu": "afternoon",
    "tối": "evening",
    "toi": "evening",
    "đêm": "night",
    "dem": "night",
    "khuya": "night",
}

# A clock time: "7pm", "7:30 pm", "19h", "19h30", "19:30", "7 giờ tối", "7 giờ 30 tối" ...
_CLOCK = (
    r"(?<![\w.,/:])(?P<h{n}>\d{{1,2}})"
    r"(?:\s*(?P<u{n}>giờ|gio|h)(?:\s*(?P<m{n}>[0-5]\d)(?![\w]))?(?![^\W\d_])|:(?P<c{n}>[0-5]\d)(?!\d)(?:\s*h(?!\w))?)?"
    r"(?!\d)"
    r"(?:\s*(?:buổi\s+|buoi\s+)?(?P<p{n}>[ap]\.?m(?!\w)|sáng|sang|trưa|trua|chiều|chieu|tối"
    r"|toi(?!\s+(?:muon|can|se|co|di|thich|dang))|đêm|dem|khuya)(?!\w))?"
)
_SINGLE_TIME = re.compile(_CLOCK.format(n=1))
_TIME_RANGE = re.compile(
    _CLOCK.format(n=1)
    + r"\s*(?:-|–|—|(?:cho\s+)?(?:đến|den|tới|toi|to|until|till)(?!\w))\s*(?:khoảng\s+|tầm\s+)?"
    + _CLOCK.format(n=2).replace(r"(?<![\w.,/:])", "")
)
_DURATION_BEFORE = re.compile(
    r"(?<!\w)(?:trong|suốt|suot|mất|mat|for|within)(?:\s+(?:khoảng|khoang|vòng|vong|about))?\s*$"
)
_DURATION_AFTER = re.compile(r"\s*(?:đồng hồ|dong ho|nữa|liền)(?!\w)")
_FROM_BEFORE = re.compile(r"(?<!\w)(?:từ|tu|from|lúc|luc|sau|after|at|between)\s*$")
_UNTIL_BEFORE = re.compile(r"(?<!\w)(?:trước|truoc|before|until|till)\s*$")


class _Clock:
    """One parsed clock time, before deciding which half of the day it refers to."""

    def __init__(self, match: re.Match[str], n: int):
        self.hour = int(match[f"h{n}"])
        self.minutes = int(match[f"m{n}"] or match[f"c{n}"] or 0) / 60.0
        period = match[f"p{n}"]
        self.period = _PERIODS[period] if period else None
        self.has_unit = bool(match[f"u{n}"] or match[f"c{n}"])
        # A bare number is only a time next to am/pm: "2 đêm" means two nights, not 02:00
        self.is_time = self.hour <= 24 and (self.has_unit or self.period in ("am", "pm"))

    def with_hint(self, lower: str) -> Optional[str]:
        """Period from the clock itself, or implied by the rest of the sentence."""
        if self.period or self.hour > 12:
            return self.period
        evening = bool(_EVENING_HINT.search(lower) or _EVENING_HINT_ASCII.search(lower))
        if self.hour <= 5 and self.hour > 0 and _AFTERNOON_HINT.search(lower) and not evening:
            return "afternoon"
        if self.hour >= 6 and evening:
            return "night"
        if self.hour >= 6 and _MORNING_HINT.search(lower):
            return "morning"
        return None

    def resolve(self, period: Optional[str]) -> float:
        """Absolute hour on the 6.0-30.0 axis, where 24.0+ is after midnight."""
        h = self.hour
        if period is None:
            value = h + 24 if h <= 5 else h
        elif h > 12:
            value = h
        elif period in ("am", "morning"):
            value = 24 + h % 12 if h % 12 <= 5 else h
        elif period == "pm":
            value = 12 + h % 12
        elif period == "noon":
            value = h + 12 if h <= 3 else h
        elif period == "afternoon":
            value = 12 + h % 12
        else:  # evening / night
            value = 24 + h % 12 if h % 12 <= 4 else h + 12
        return value + self.minutes

    def readings(self) -> List[float]:
        """Every time this clock face can mean on the 0.0-36.0 axis."""
        step = 12 if self.hour <= 12 else 24
        return [self.hour % 24 + self.minutes + k for k in range(0, 36, step)]


def _resolve_range(first: _Clock, second: _Clock, lower: str) -> Optional[Tuple[float, float]]:
    if first.period is None and first.hour <= 12 and second.period is not None:
        # "7 đến 10 giờ tối", "10 to 2am": the start is the latest reading before the end
        end = second.resolve(second.period)
        before = [r for r in first.readings() if r < end]
        if not before:
            return None
        start = max(before)
    else:
        start = first.resolve(first.with_hint(lower))
        if second.period is None:
            end = min((r for r in second.readings() if r > start), default=start)
        else:
            end = second.resolve(second.period)
            if end <= start:
                end += 24.0
    start, end = max(6.0, start), min(30.0, end)
    return (start, end) if end - start >= 0.5 else None


def _parse_time_window(lower: str) -> Tuple[float, float]:
    """Parse Vietnamese and English time expressions into [start_hour, end_hour]
    where hours after midnight (00:00 - 06:00 next day) are represented as 24.0 - 30.0.

    A number only counts as a time when it carries a unit (h, giờ, :MM, am, pm), so group sizes
    ("2-3 người") and prices ("10-20k") are left alone.
    """
    text = re.sub(r"(?<!\w)(?:nửa đêm|nua dem|midnight)(?!\w)", "0h đêm", lower)

    # 1. Explicit range: "từ 22h đến 2h", "19h30-23h", "7 đến 10 giờ tối", "from 10pm to 2am"
    durations: List[Tuple[int, int]] = []
    for match in _TIME_RANGE.finditer(text):
        first, second = _Clock(match, 1), _Clock(match, 2)
        if first.hour > 24 or second.hour > 24 or not (first.is_time or second.is_time):
            continue
        before = text[: match.start()]
        if _DURATION_BEFORE.search(before) or _DURATION_AFTER.match(text, match.end()):
            durations.append(match.span())
            continue
        if (
            not first.is_time
            and second.period is None
            and second.hour <= 5
            and not _FROM_BEFORE.search(before)
        ):
            durations.append(match.span())  # "đi chơi 2-3 giờ" is a duration
            continue
        window = _resolve_range(first, second, text)
        if window:
            return window

    # 2. Single time: "sau 0h đêm", "1h sáng", "lúc 8 giờ tối", "after 5pm", "trước 22h"
    for match in _SINGLE_TIME.finditer(text):
        if any(lo <= match.start() < hi for lo, hi in durations):
            continue
        clock = _Clock(match, 1)
        before = text[: match.start()]
        if not clock.is_time or _DURATION_BEFORE.search(before) or _DURATION_AFTER.match(text, match.end()):
            continue
        period = clock.with_hint(text)
        if period is None and 6 <= clock.hour <= 12:
            continue  # "8h" alone could be morning or evening: use the default evening window
        if clock.hour == 24 and period is None and not _FROM_BEFORE.search(before):
            continue  # "mở cửa 24h" describes the venue
        t = clock.resolve(period)
        if _UNTIL_BEFORE.search(before):
            end = max(7.0, t)
            return max(6.0, min(18.0, end - 3.5)), end
        t = min(max(t, 6.0), 29.0)
        return t, min(30.0, t + 3.5)

    # 3. The current time in Hanoi
    if _NOW.search(text):
        now = dt.datetime.now(_HANOI_TZ)
        t = now.hour + (now.minute // 30) / 2
        t = min(29.0, t + 24.0 if t < 6.0 else t)
        return t, min(30.0, t + 3.5)

    # 4. Keyword fallbacks
    if _keyword_pattern("xuyên đêm").search(text):
        return 24.0, 27.5
    if _keyword_pattern("khuya", "late night", "late-night", "sleepless").search(text):
        return 22.5, 26.5  # 22:30 -> 02:30 (+1)
    if _MORNING_VISIT.search(text) and not _EVENING_HINT.search(text):
        return 8.0, 12.0
    if _keyword_pattern("chiều", "hoàng hôn", "afternoon", "sunset").search(text):
        return 15.5, 22.0

    return 18.0, 23.0


_MILLION = re.compile(
    r"(?<![\w.,])(?P<whole>\d{1,3})(?:[.,](?P<frac>\d{1,2}))?\s*"
    r"(?:(?:triệu|trieu|million)(?!\w)|tr(?![^\W\d_]))"
    r"(?:\s*(?:(?P<half>rưỡi|ruoi)(?!\w)"
    r"|(?P<tail>\d{1,3})(?P<tail_k>\s*(?:k|nghìn|nghin|ngàn|ngan)(?!\w))?(?=\s*(?:$|[^\w\s]|đ|vnd))))?"
)
_THOUSAND = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d{1,4})\s*(?:k|nghìn|nghin|ngàn|ngan|nhìn|cành)(?!\w)"
)
_GROUPED_VND = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+)(?!\d)")
_RAW_VND = re.compile(r"(?<![\w.,])(\d{4,8})\s*(?:đ|đồng|dong|vnd)(?!\w)")
_MIN_BUDGET, _MAX_BUDGET = 5_000, 20_000_000


def _amounts_vnd(lower: str) -> Iterator[int]:
    for m in _MILLION.finditer(lower):
        value = float(f"{m['whole']}.{m['frac'] or 0}") * 1_000_000
        if m["half"]:
            value += 500_000
        elif m["tail"]:
            # "1tr5" = 1.5M, "1tr250" = 1.25M, "1 triệu 50k" = 1.05M
            value += int(m["tail"]) * (1_000 if m["tail_k"] else 10 ** (6 - len(m["tail"])))
        yield int(round(value))
    for m in _THOUSAND.finditer(lower):
        yield int(re.sub(r"[.,]", "", m[1])) * 1000
    for m in _GROUPED_VND.finditer(lower):
        yield int(re.sub(r"[.,]", "", m[1]))
    for m in _RAW_VND.finditer(lower):
        yield int(m[1])


def _parse_budget(lower: str) -> Tuple[int, Optional[int]]:
    """Return (trip_budget_vnd, strict_max_item_cost_vnd)."""
    for amount in _amounts_vnd(lower):
        if _MIN_BUDGET <= amount <= _MAX_BUDGET:
            return amount, amount

    if _keyword_pattern("miễn phí", "0đ", "0 đồng", "free").search(lower):
        return 0, 0
    if _keyword_pattern("giá rẻ", "tiết kiệm", "bình dân", "sinh viên", "cheap", "budget").search(lower):
        return 100000, 65000
    if _keyword_pattern("cao cấp", "sang trọng", "luxury").search(lower):
        return 900000, None
    if _keyword_pattern("rẻ").search(lower):
        return 100000, None  # a wish, not a limit: prefer cheap places without hiding the rest

    return 450000, None


_RAINY = _keyword_pattern("mưa", "troi mua", "rain", "rainy", "trong nhà", "indoor")

_COMPANION_PATTERNS = [
    ("family", _keyword_pattern(
        "gia đình", "cả nhà", "trẻ em", "trẻ con", "trẻ nhỏ", "con nhỏ", "con nít", "bé", "bố mẹ", "family", "families",
        "kid", "child", "children",
    )),
    ("couple", _keyword_pattern("hẹn hò", "cặp đôi", "lãng mạn", "người yêu", "couple", "romantic", "date")),
    ("solo", _keyword_pattern("một mình", "1 mình", "solo", "alone")),
]

# Wards whose name is not also a landmark, a street or an older, wider area
_BARE_WARD_NAMES = {"Cửa Nam", "Nghĩa Đô", "Yên Hòa", "Ô Chợ Dừa", "Giảng Võ", "Ngọc Hà", "Vĩnh Tuy"}


def _ward_pattern(ward: str) -> re.Pattern[str]:
    name = short_name(ward).lower()
    phrases = [ward.lower(), f"{name} ward", f"{name} commune"]
    if short_name(ward) in _BARE_WARD_NAMES:
        phrases.append(name)
    return _keyword_pattern(*phrases)


# "Phường Hoàn Kiếm" is one ward; "Hoàn Kiếm" alone means the wider area people know by that name
_DISTRICT_PATTERNS = [(w["name"], _ward_pattern(w["name"])) for w in load_wards()] + [
    ("Hoàn Kiếm", _keyword_pattern("hoàn kiếm", "phố cổ", "old quarter", "hồ gươm", "đồng xuân")),
    ("Tây Hồ", _keyword_pattern("tây hồ", "west lake", "hồ tây")),
    ("Ba Đình", _keyword_pattern("ba đình", "trúc bạch")),
    ("Đống Đa", _keyword_pattern("đống đa")),
    ("Hai Bà Trưng", _keyword_pattern("hai bà trưng")),
    ("Cầu Giấy", _keyword_pattern("cầu giấy")),
    ("Từ Liêm", _keyword_pattern("từ liêm", "mỹ đình")),
    ("Thanh Xuân", _keyword_pattern("thanh xuân")),
    ("Hoàng Mai", _keyword_pattern("hoàng mai", "linh đàm")),
    # The bridge and the market of that name stand on the other side of the river
    ("Long Biên", re.compile(rf"(?<!cầu )(?<!cau )(?<!chợ )(?<!cho ){_keyword_pattern('long biên').pattern}(?! (?:bridge|market))")),
    ("Hà Đông", _keyword_pattern("hà đông")),
]
_AREA_NAMES = tuple(f" {_name.lower()} " for _name, _ in _DISTRICT_PATTERNS)

# Heritage keywords that are also the name of one specific place
_LANDMARK_KEYWORDS = ("hỏa lò", "hoàng thành", "văn miếu")

_CATEGORY_PATTERNS = [
    (
        "night_food",
        _keyword_pattern(
            "đi ăn", "ăn gì", "ăn đêm", "ăn khuya", "ăn tối", "ăn vặt", "ăn sáng", "ăn trưa", "ăn ở đâu",
            "ăn đâu", "ăn ngon", "ăn chỗ nào", "ăn uống", "chỗ ăn", "đồ ăn", "món ăn", "quán ăn", "nhà hàng", "hải sản", "cơm", "ốc", "món gì", "đói",
            "ẩm thực", "phở", "bún", "cháo", "xôi", "bánh mì", "bánh cuốn", "chả cá", "mì", "nướng",
            "lẩu", "chè", "kem", "food", "foodie", "eat", "dinner", "hungry", "restaurant", "snack", "noodle", "porridge",
        ),
    ),
    (
        "nightlife_cafe",
        _keyword_pattern(
            "uống gì", "đi uống", "cà phê", "cafe", "café", "coffee", "bia", "bar", "pub", "cocktail",
            "jazz", "nhạc sống", "acoustic", "rooftop", "beer", "drink",
        ),
    ),
    (
        "heritage_night",
        _keyword_pattern(
            "tour đêm", "di tích", "di sản", "lịch sử", *_LANDMARK_KEYWORDS, "đền", "chùa",
            "nhà cổ", "heritage", "history", "historic", "historical", "temple", "citadel", "prison",
        ),
    ),
    (
        "culture_art",
        _keyword_pattern(
            "múa rối", "nhà hát", "kịch", "xiếc", "circus", "nghệ thuật", "triển lãm", "tuồng", "chèo", "ca trù", "phố sách", "art",
            "puppet", "opera", "theatre", "theater", "show", "gallery", "galleries",
        ),
    ),
    (
        "walking_market",
        _keyword_pattern(
            "chợ đêm", "chợ hoa", "phố đi bộ", "mua sắm", "dạo phố", "market", "walking street", "shopping",
        ),
    ),
    (
        "scenic_view",
        _keyword_pattern(
            "ngắm cảnh", "hóng gió", "cầu long biên", "cầu nhật tân", "xe buýt 2 tầng", "view", "skyline",
            "bridge",
        ),
    ),
]


def _kind(name: str, asked: Tuple[str, ...], in_name: Tuple[str, ...]) -> Tuple[str, re.Pattern[str], re.Pattern[str]]:
    return name, _keyword_pattern(*asked), _keyword_pattern(*in_name)


# Kinds of places narrower than a category: (kind, words in the question, words in the names of such places)
_KINDS = [
    _kind("museum", ("bảo tàng", "museum"), ("bảo tàng", "museum")),
    _kind("church", ("nhà thờ", "church", "cathedral"), ("nhà thờ", "church", "cathedral")),
    _kind("temple", ("đền", "chùa", "temple", "pagoda"), ("đền", "chùa", "phủ tây hồ", "temple", "pagoda")),
    _kind("cinema", ("rạp phim", "xem phim", "chiếu phim", "cinema", "movie"), ("rạp phim", "chiếu phim", "cinema", "bhd star", "cinex", "rạp tháng 8")),
    _kind("aquarium", ("thủy cung", "thuỷ cung", "aquarium"), ("thủy cung", "aquarium")),
    _kind("mall", ("trung tâm thương mại", "tttm", "mall", "shopping mall"), ("mall", "vincom", "plaza", "hanoi centre")),
    _kind("night market", ("chợ đêm", "night market"), ("chợ đêm", "night market")),
    _kind("walking street", ("phố đi bộ", "walking street", "pedestrian street"), ("phố đi bộ", "không gian đi bộ", "walking street")),
    _kind("park", ("công viên", "vườn hoa", "park"), ("công viên", "vườn hoa", "vườn bách thảo", "park")),
]


_KIND_CATEGORY = {
    "church": "heritage_night", "temple": "heritage_night", "cinema": "culture_art", "aquarium": "culture_art",
    "mall": "walking_market", "night market": "walking_market", "walking street": "walking_market",
    "park": "scenic_view",
}


def _is_kind(poi: Dict[str, Any], kind: str) -> bool:
    if poi["category"] in ("night_food", "nightlife_cafe"):
        return False
    name = _normalize_message(poi["name"])
    if kind == "temple" and name.startswith(("công viên", "phố", "hồ")):  # named after a temple nearby
        return False
    pattern = next(in_name for name, _, in_name in _KINDS if name == kind)
    return bool(pattern.search(f"{name} | {(poi.get('name_en') or '').lower()}"))


# Unaccented "pho" is the dish, unless it reads as "phố" (street) in a place name
_ASCII_PHO = re.compile(
    r"(?<!\w)pho(?!\w)(?!\s+(?:co|di bo|sach|bich hoa|bia|hang|ta hien|trang tien|phung hung|tay|dem)(?!\w))"
)


# "hoả lò" and "hỏa lò" are both valid spellings; use the one found in the dataset
_OLD_STYLE_TONES = [
    ("oà", "òa"), ("oá", "óa"), ("oả", "ỏa"), ("oã", "õa"), ("oạ", "ọa"),
    ("oè", "òe"), ("oé", "óe"), ("oẻ", "ỏe"), ("oẽ", "õe"), ("oẹ", "ọe"),
]


def _normalize_message(text: str) -> str:
    lower = unicodedata.normalize("NFC", text).lower()
    for new, old in _OLD_STYLE_TONES:
        lower = re.sub(rf"{new}(?!\w)", old, lower)
    return lower


_SHORT_NAMES = {"lăng bác": "lăng chủ tịch hồ chí minh"}
_GENERIC_NAME_WORDS = {
    "hà", "nội", "hanoi", "việt", "nam", "vietnam", "đêm", "night", "the", "of", "and",
    "quán", "cà", "phê", "nhà", "cửa", "tiệm", "coffee", "cafe", "bar", "restaurant", "rạp", "phim", "cinema", "cinemas",
}


@lru_cache(maxsize=20_000)
def _place_phrases(place_name: str, name_en: str) -> frozenset[str]:
    """Proper-noun word pairs of a POI name, e.g. {"hỏa lò"} for "Di tích Nhà tù Hỏa Lò - Tour Đêm"."""
    full_name = _normalize_message(place_name)
    phrases = {landmark for landmark in _LANDMARK_KEYWORDS if landmark in full_name}
    phrases |= {short for short, name in _SHORT_NAMES.items() if name == full_name}
    if re.match(r"bảo tàng .+ việt nam$", full_name):
        phrases.add(full_name.removesuffix(" việt nam"))
    english_museum = re.search(r"museum of (\w+)$", _normalize_message(name_en))
    if english_museum:
        phrases.add(f"{english_museum[1]} museum")
    if (
        len(full_name.split()) >= 2
        and not _GENERIC_NAME_WORDS.issuperset(full_name.split())
        and not any(pat.fullmatch(full_name) for _, pat in _DISTRICT_PATTERNS + _CATEGORY_PATTERNS)
    ):
        phrases.add(full_name)
    for name in (place_name, name_en):
        for segment in re.split(r"[^\w\s]+", unicodedata.normalize("NFC", name)):
            words = segment.split()
            for first, second in zip(words, words[1:]):
                if not (first[0].isupper() and second[0].isupper()):
                    continue
                phrase = _normalize_message(f"{first} {second}")
                if _GENERIC_NAME_WORDS.intersection(phrase.split()):
                    continue
                if any(pat.search(phrase) for _, pat in _DISTRICT_PATTERNS + _CATEGORY_PATTERNS):
                    continue
                if any(f" {phrase} " in area for area in _AREA_NAMES):  # "Bà Trưng" of "Đền Hai Bà Trưng"
                    continue
                phrases.add(phrase)
    return frozenset(phrases)


def find_mentioned_pois(message: str, pois: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """POIs the user refers to by name. Phrases shared by several places are not distinctive."""
    lower = _normalize_message(message)
    by_phrase: Dict[str, List[Dict[str, Any]]] = {}
    for poi in pois:
        for phrase in _place_phrases(poi.get("name") or "", poi.get("name_en") or ""):
            by_phrase.setdefault(phrase, []).append(poi)
    found: Dict[str, Dict[str, Any]] = {}
    for phrase, owners in by_phrase.items():
        # "hạ cờ ở lăng Bác": there the nickname only tells where
        only_place = r"(?<!ở )(?<!gần )(?<!quanh )(?<!near )" if phrase in _SHORT_NAMES else ""
        if len(owners) <= 2 and re.search(
            rf"(?<!\w){only_place}(?:{re.escape(phrase)}|{re.escape(strip_accents(phrase))})(?!\w)", lower
        ):
            found.update((p["id"], p) for p in owners)
    return list(found.values())


_TODAY = _keyword_pattern("hôm nay", "tối nay", "đêm nay", "chiều nay", "sáng nay", "trưa nay", "today", "tonight")
_TOMORROW = re.compile(
    r"(?<!\w)(?:(?:ngày|sáng|trưa|chiều|tối|đêm|ngay|sang|trua|chieu|toi|dem) mai|tomorrow)(?!\w)"
    r"|^\W*mai (?:mình|tôi|tớ|em|anh|chị|bọn|nhóm|cả|đi|muốn|có|là)(?!\w)"
)
_IN_TWO_DAYS = _keyword_pattern("ngày kia", "ngày mốt", "day after tomorrow")
_WEEKEND = _keyword_pattern("cuối tuần", "weekend")
_NEXT_WEEK = _keyword_pattern("tuần sau", "tuần tới", "next week")
_WEEKDAY = re.compile(
    r"(?<!\w)(?:(?:thứ|thu) ?(?P<vi>hai|ba|tư|tu|năm|nam|sáu|sau|bảy|bẩy|bay|[2-7])|t(?P<short>[2-7])"
    r"|(?P<sunday>chủ nhật|chủ nhựt|chu nhat|cn)"
    r"|(?P<en>monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?)(?!\w)"
)
_WEEKDAY_NUMBERS = {
    "hai": 0, "ba": 1, "tư": 2, "tu": 2, "năm": 3, "nam": 3, "sáu": 4, "sau": 4, "bảy": 5, "bẩy": 5, "bay": 5,
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
}
# "phố sách 19/12" is a name, so a date needs the word "ngày" or a year
_DATE = re.compile(
    r"(?<!\w)(?:(?:ngày|ngay|hôm|hom|on) (\d{1,2})(?:[/-]| tháng | thang )(\d{1,2})(?:[/-](\d{4}))?"
    r"|(\d{1,2})[/-](\d{1,2})[/-](\d{4}))(?!\w)"
)


def _parse_day(lower: str) -> Optional[Tuple[Any, ...]]:
    """The day a message is about, relative to the day it is read; None when it names no day."""
    date = _DATE.search(lower)
    if date:
        day, month, year = [g for g in date.groups()[:3]] if date[1] else date.groups()[3:]
        return "date", int(day), int(month), int(year) if year else None
    if _IN_TWO_DAYS.search(lower):
        return "in", 2
    if _TOMORROW.search(lower):
        return "in", 1
    if _TODAY.search(lower) or _NOW.search(lower):
        return "in", 0
    weekday = _WEEKDAY.search(lower)
    if weekday:
        name = weekday["vi"] or weekday["short"] or weekday["en"]
        number = 6 if weekday["sunday"] else int(name) - 2 if name.isdigit() else _WEEKDAY_NUMBERS[name]
        return ("next_week" if _NEXT_WEEK.search(lower) else "weekday"), number
    if _WEEKEND.search(lower):
        return ("next_week", 5) if _NEXT_WEEK.search(lower) else ("weekend",)
    return None


def _resolve_day(day: Optional[Tuple[Any, ...]], today: Optional[dt.date]) -> Optional[dt.date]:
    if not day or not today:
        return None
    kind, *values = day
    if kind == "in":
        return today + dt.timedelta(days=values[0])
    if kind == "weekday":
        return today + dt.timedelta(days=(values[0] - today.weekday()) % 7)
    if kind == "weekend":
        return today if today.weekday() >= 5 else today + dt.timedelta(days=5 - today.weekday())
    if kind == "next_week":
        return today + dt.timedelta(days=7 - today.weekday() + values[0])
    number, month, year = values
    try:
        date = dt.date(year or today.year, month, number)
        return date if year or date >= today else date.replace(year=today.year + 1)
    except ValueError:
        return None


def parse_context_from_message(message: str) -> Dict[str, Any]:
    lower = _normalize_message(message)
    start_h, end_h = _parse_time_window(lower)
    budget, strict_max_cost = _parse_budget(lower)

    weather = "rainy" if _RAINY.search(lower) else "clear"
    companion = next((name for name, pat in _COMPANION_PATTERNS if pat.search(lower)), "friends")
    pref_dist = next((name for name, pat in _DISTRICT_PATTERNS if pat.search(lower)), "all")

    # Detect explicit category intent
    cats: List[str] = [name for name, pat in _CATEGORY_PATTERNS if pat.search(lower)]
    if "night_food" not in cats and _ASCII_PHO.search(lower):
        cats.insert(0, "night_food")

    kind = next((name for name, asked, _ in _KINDS if asked.search(lower)), None)
    if {"night_food", "nightlife_cafe"}.intersection(cats):
        kind = None  # "cà phê gần nhà thờ" asks for a café
    if "heritage_night" in cats and start_h < 17.0:
        cats.append("daytime_heritage")

    strict_categories = len(cats) > 0
    if not cats:
        cats = ["heritage_night", "night_food", "walking_market", "nightlife_cafe"]

    # Day words say nothing about the place, yet "thứ hai" would match "Hai Bà Trưng"
    text = unicodedata.normalize("NFC", message)
    for pattern in (_DATE, _WEEKDAY, _NEXT_WEEK):
        for match in reversed(list(pattern.finditer(text.lower()))):
            text = text[: match.start()] + text[match.end():]
    query_text = re.sub(r"\s+", " ", text).strip() if len(text) < len(message) else message

    return {
        "query_text": query_text or message,
        "start_hour": start_h,
        "end_hour": end_h,
        "budget_vnd": budget,
        "strict_max_cost_vnd": strict_max_cost,
        "strict_categories": strict_categories,
        "kind": kind,
        "day": _parse_day(lower),
        "companion": companion,
        "weather": weather,
        "preferred_categories": cats,
        "preferred_district": pref_dist,
    }


def categories_from_text(text: str) -> List[str]:
    """Kinds of places a free-text wish names; every evening kind when it names none."""
    ctx = parse_context_from_message(text)
    lower = _normalize_message(text)
    named = ctx["preferred_categories"] if ctx["strict_categories"] else []
    named = named + [_KIND_CATEGORY[kind] for kind, asked, _ in _KINDS if kind in _KIND_CATEGORY and asked.search(lower)]
    if named:
        return list(dict.fromkeys(named))
    return ["heritage_night", "culture_art", "walking_market", "night_food", "nightlife_cafe", "scenic_view"]


# ---------------------------------------------------------------- conversation

_SOCIAL = (
    r"(?:"
    r"(?:xin\s+)?chào(?:\s+(?:bạn|em|anh|chị|ad|trợ lý|mọi người|cả nhà|buổi tối))?|xin chao|chao ban"
    r"|hi|hello|hey|alo|good (?:evening|morning|afternoon)"
    r"|(?:cảm|cám) ơn(?:\s+(?:bạn|em|anh|chị|ad))?(?:\s+(?:nhiều|rất nhiều))?|cam on(?: ban)?(?: nhieu)?"
    r"|thank you(?: (?:so|very) much)?|thanks(?: a lot)?|tks"
    r"|tạm biệt|tam biet|goodbye|bye(?:\s*bye)?|ok(?:e|ay)?"
    r")(?:\s+(?:nhé|nha|nhe|ạ|there))?"
)
_SOCIAL_START = re.compile(rf"^\W*{_SOCIAL}(?!\w)\W*")
_SOCIAL_END = re.compile(rf"\W+{_SOCIAL}\W*$")
_THANKS = re.compile(r"(?<!\w)(?:(?:cảm|cám) ơn|cam on|thank|thanks|tks|tạm biệt|tam biet|goodbye|bye)(?!\w)")
_ABOUT_ASSISTANT = re.compile(
    r"(?<!\w)(?:bạn|ban|em|mày)\s+(?:(?:có thể|co the)\s+)?(?:giúp|giup|làm|lam|biết|biet)(?:\s+(?:được|duoc|mình|minh|tôi|toi|những|nhung))*"
    r"\s+(?:gì|gi)(?!\w)|(?:bạn|ban) (?:là|la) ai|what can you do|who are you|what is this|^\W*(?:help|giúp với|giúp mình|giup minh)\W*$"
)
_OFF_TOPIC = _keyword_pattern(
    "thời tiết", "dự báo", "nhiệt độ", "weather", "forecast", "temperature", "giá vàng", "chứng khoán", "cổ phiếu",
    "bitcoin", "tỷ giá", "tỉ giá", "xổ số", "bóng đá", "tỉ số", "tỷ số", "lập trình", "bài tập", "gold price",
    "stock price", "exchange rate", "football", "homework", "president",
    # attempts to give the assistant new orders
    "system prompt", "previous instructions", "chỉ dẫn trước", "api key", "anthropic_api_key",
)

_FOLLOW_UP = re.compile(
    r"^\W*(?:còn|con|thế còn|the con|thế|vậy|vay|nếu|neu)(?!\w)|(?<!\w)(?:"
    r"hơn|hon|khác|khac|nữa|nua|thì sao|thi sao|what about|how about|another|others?|else|instead|more"
    r"|cheaper|closer|later|earlier|quieter)(?!\w)"
)
_ASKS_CHEAPER = re.compile(r"(?<!\w)(?:rẻ hơn|re hon|ít tiền hơn|bớt đắt|mềm hơn|cheaper|less expensive)(?!\w)")


def _strip_social(message: str) -> str:
    """The request without greetings and thanks around it ("" when there is nothing else)."""
    text = unicodedata.normalize("NFC", message).strip()
    for pattern in (_SOCIAL_START, _SOCIAL_START, _SOCIAL_END, _SOCIAL_END):
        match = pattern.search(text.lower())
        if match:
            text = (text[: match.start()] + text[match.end():]).strip()
    return text


def _merge_context(previous: Dict[str, Any], message: str, shown: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Context of a follow-up: whatever the new message does not mention is carried over."""
    new, blank = parse_context_from_message(message), parse_context_from_message("")
    merged = dict(previous)
    if (new["start_hour"], new["end_hour"]) != (blank["start_hour"], blank["end_hour"]):
        merged.update(start_hour=new["start_hour"], end_hour=new["end_hour"])
    if (new["budget_vnd"], new["strict_max_cost_vnd"]) != (blank["budget_vnd"], blank["strict_max_cost_vnd"]):
        merged.update(budget_vnd=new["budget_vnd"], strict_max_cost_vnd=new["strict_max_cost_vnd"])
    for field in ("day", "companion", "weather", "preferred_district"):
        if new[field] != blank[field]:
            merged[field] = new[field]
    if new["strict_categories"] or new["kind"]:
        merged.update(
            strict_categories=new["strict_categories"], preferred_categories=new["preferred_categories"],
            kind=new["kind"], query_text=message,
        )
    else:
        merged["query_text"] = f"{previous['query_text']} {message}"[-800:]
    if shown and _ASKS_CHEAPER.search(_normalize_message(message)):
        cap = max(0, min(p["avg_cost_vnd"] for p in shown) - 1000)
        merged.update(budget_vnd=cap, strict_max_cost_vnd=cap)
    return merged


def _is_follow_up(message: str) -> bool:
    lower = _normalize_message(message)
    if _FOLLOW_UP.search(lower):
        return True
    ctx, blank = parse_context_from_message(message), parse_context_from_message("")
    adds_something = any(ctx[k] != blank[k] for k in ctx if k != "query_text")
    return adds_something and not ctx["strict_categories"] and not ctx["kind"] and len(lower.split()) <= 6


def resolve_context(
    message: str, history: List[Dict[str, Any]], pois: List[Dict[str, Any]]
) -> Tuple[Dict[str, Any], set[str]]:
    """Parsed context of the message in its conversation, and ids of places not to repeat."""
    if not history or not _is_follow_up(message):
        return parse_context_from_message(message), set()

    previous: Optional[Dict[str, Any]] = None
    shown: List[str] = []  # places shown since the current topic started
    last_shown: List[Dict[str, Any]] = []
    for turn in history:
        if turn["role"] == "assistant":
            ids = turn.get("poi_ids") or []
            last_shown = [p for p in pois if p["id"] in ids] or last_shown
            shown += ids
            continue
        request = _strip_social(turn["content"])
        if not request or _ABOUT_ASSISTANT.search(_normalize_message(request)):
            continue
        if previous is not None and _is_follow_up(request):
            previous = _merge_context(previous, request, last_shown)
        else:
            previous, shown = parse_context_from_message(request), []
    if previous is None:
        return parse_context_from_message(message), set()

    return _merge_context(previous, message, last_shown), set(shown)


# Which constraints to give up, in order, until something matches. Every relaxation is reported.
_RELAXATION_STEPS: List[Tuple[str, ...]] = [
    (),
    ("cost_slightly",),
    ("district",),
    ("district", "cost_slightly"),
    ("cost",),
    ("district", "cost"),
    ("time",),
    ("time", "district"),
    ("time", "district", "cost"),
    ("time", "district", "cost", "category"),
]
_COST_SLACK_VND = 30_000
_MAX_RESULTS = 4

_TEXT = {
    "vi": {
        "hello": "Chào bạn! Bạn muốn ăn gì, uống gì hay đi đâu buổi tối ở Hà Nội? Cứ kèm giờ, khu vực hoặc số tiền "
        "nếu có, ví dụ: “10 giờ tối ăn phở gần Hồ Gươm, dưới 80k”.",
        "thanks": "Không có gì, chúc bạn một buổi tối vui ở Hà Nội! Cần thêm chỗ nào thì cứ hỏi mình nhé.",
        "about": "Mình gợi ý chỗ ăn, uống, xem và dạo chơi buổi tối ở Hà Nội theo giờ, khu vực, số tiền và người đi "
        "cùng. Có gợi ý rồi, bạn bấm “Lập lịch trình từ câu hỏi này” để mình xếp thành một tuyến đi.",
        "off_topic": "Chuyện này mình không rành. Mình chỉ giúp được việc tìm chỗ ăn, uống, xem và dạo chơi buổi tối "
        "ở Hà Nội. Bạn thử hỏi “tối nay đi đâu chơi?” nhé.",
        "unknown": "Mình chưa có địa điểm nào khớp với câu này. Bạn thử nói rõ hơn món ăn, loại hình hoặc khu vực, "
        "ví dụ: “cà phê yên tĩnh ở Tây Hồ”.",
    },
    "en": {
        "hello": "Hi! What would you like to eat, drink or see in Hanoi tonight? Add a time, area or budget if you "
        "have one, for example: “pho near Hoan Kiem at 10pm under 80k”.",
        "thanks": "You're welcome, have a great evening in Hanoi! Just ask if you need another place.",
        "about": "I suggest places to eat, drink, see and stroll in Hanoi in the evening, based on time, area, budget "
        "and company. Then press “Plan an evening from this” to turn them into a route.",
        "off_topic": "I can't help with that. I only know places to eat, drink, see and stroll in Hanoi in the "
        "evening. Try “where should I go tonight?”.",
        "unknown": "I have no place that matches this. Try naming a dish, a kind of place or an area, for example: "
        "“quiet cafe in Tay Ho”.",
    },
}


def _clock(hour: float) -> str:
    return format_hour(hour).split(" ")[0]


def _area_label(area: str, vi: bool) -> str:
    if area.startswith(("Phường ", "Xã ")):
        return area if vi else next(w["name_en"] for w in load_wards() if w["name"] == area)
    return f"khu {area}" if vi else area


_DAY_NAMES = {
    "vi": ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}


def closing_days_text(week: Optional[Week], lang: str) -> str:
    """"nghỉ thứ Hai", "chỉ mở thứ Sáu, thứ Bảy", or "" when open daily or unknown."""
    if not week or all(week):
        return ""
    names, vi = _DAY_NAMES[lang], lang == "vi"
    is_open = [names[d] for d in range(7) if week[d]]
    shut = [names[d] for d in range(7) if not week[d]]
    if len(shut) <= 3:
        return f"{'nghỉ' if vi else 'closed on'} {', '.join(shut)}"
    return f"{'chỉ mở' if vi else 'only open on'} {', '.join(is_open)}"


def _date_text(date: dt.date, lang: str) -> str:
    name = _DAY_NAMES[lang][date.weekday()]
    return f"{name} ngày {date.day} tháng {date.month}" if lang == "vi" else f"{name} {date.day} {date:%B}"


def _vnd(amount: int, lang: str) -> str:
    return f"{amount:,}".replace(",", ".") + "đ" if lang == "vi" else f"{amount:,} VND"


class RAGTourismAssistant:
    def __init__(self, recommender: ContrastiveRecommender):
        self.recommender = recommender

    def _retrieve(
        self, ctx: Dict[str, Any], pois: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], Tuple[str, ...]]:
        """Return (results, relaxed constraints) for the strictest step that finds anything."""
        kind = ctx.get("kind")
        if kind:
            found = self._search({**ctx, "strict_categories": False}, [p for p in pois if _is_kind(p, kind)])
            results, relaxed = found
            if results and not (relaxed and ctx["strict_categories"]) and len(results) < _MAX_RESULTS:
                # Too few of that kind: add the closest alternatives, then the ones closed at that time
                ids = {item["poi"]["id"] for item in results}
                rest = [p for p in pois if p["id"] not in ids]
                more: List[Dict[str, Any]] = []
                if ctx["strict_categories"]:
                    more, more_relaxed = self._search(ctx, rest)
                    more = [] if more_relaxed else more
                else:
                    more = self.recommender.recommend(
                        ctx=ctx, top_k=_MAX_RESULTS, max_cost_vnd=ctx["strict_max_cost_vnd"],
                        pois=[p for p in rest if _is_kind(p, kind) and in_area(p, ctx["preferred_district"])],
                    )
                results = (results + more)[:_MAX_RESULTS]
            if results:
                return results, relaxed
        return self._search(ctx, pois)

    def _search(
        self, ctx: Dict[str, Any], pois: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], Tuple[str, ...]]:
        max_cost = ctx["strict_max_cost_vnd"]
        district = ctx["preferred_district"]
        for relaxed in _RELAXATION_STEPS:
            if max_cost is None and {"cost", "cost_slightly"}.intersection(relaxed):
                continue
            if district == "all" and "district" in relaxed:
                if relaxed != _RELAXATION_STEPS[-1]:
                    continue
            cost_cap = max_cost
            if "cost" in relaxed:
                cost_cap = None
            elif "cost_slightly" in relaxed:
                cost_cap = max_cost + _COST_SLACK_VND
            keep_time = "time" not in relaxed
            results = self.recommender.recommend(
                ctx=ctx,
                pois=[
                    p for p in pois
                    if "district" in relaxed or in_area(p, district)
                ],
                top_k=_MAX_RESULTS,
                enforce_open_window=keep_time,
                only_night_economy=keep_time and ctx["end_hour"] >= 20.0,
                enforce_categories=ctx["strict_categories"] and "category" not in relaxed,
                max_cost_vnd=cost_cap,
            )
            if results:
                return results, relaxed
        return [], ()

    def retrieve(
        self,
        message: str,
        pois: List[Dict[str, Any]],
        history: Optional[List[Dict[str, Any]]] = None,
        today: Optional[dt.date] = None,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Tuple[str, ...], int]:
        """Return (context, places to show, relaxed constraints, how many of them the user named)."""
        ctx, already_shown = resolve_context(message, history or [], pois)
        date = _resolve_day(ctx["day"], today)
        ctx["date"] = date and date.isoformat()
        pois = [on_date(p, date, ctx["start_hour"], ctx["end_hour"]) if date else with_week(p) for p in pois]
        fresh = [p for p in pois if p["id"] not in already_shown and not p.get("closed_day")]
        retrieved, relaxed = self._retrieve(ctx, fresh)

        # A place the user names always comes first, even if it is closed or over budget then
        mentioned = find_mentioned_pois(message, pois)
        if {"night_food", "nightlife_cafe"}.intersection(ctx["preferred_categories"]) and ctx["strict_categories"]:
            # "ăn ở phố Chùa Láng": a closed pagoda is only the landmark here
            mentioned = [
                p for p in mentioned
                if p["category"] in ctx["preferred_categories"]
                or not p.get("closed_day")
                and poi_open_overlap(ctx["start_hour"], ctx["end_hour"], p["open_hour"], p["close_hour"]) >= 0.45
            ]
        named: List[Dict[str, Any]] = []
        if mentioned:
            named = self.recommender.recommend(ctx=ctx, pois=mentioned, top_k=2, include_minor=True)
            named_ids = {item["poi"]["id"] for item in named}
            others = [item for item in retrieved if item["poi"]["id"] not in named_ids]
            retrieved = (named + others)[:_MAX_RESULTS]
        for item in retrieved:
            p = item["poi"]
            overlap = poi_open_overlap(
                ctx["start_hour"], ctx["end_hour"], float(p["open_hour"]), float(p["close_hour"])
            )
            item["open_in_window"] = overlap >= 0.45 and not p.get("closed_day")
        return ctx, retrieved, relaxed, len(named)

    def _small_talk(self, message: str, request: str, pois: List[Dict[str, Any]], has_history: bool) -> Optional[str]:
        """Kind of canned reply for messages that are not a request for places, else None."""
        if not re.search(r"\w", request):
            return "thanks" if _THANKS.search(_normalize_message(message)) else "hello"
        lower = _normalize_message(request)
        if _ABOUT_ASSISTANT.search(lower):
            return "about"
        ctx, blank = parse_context_from_message(request), parse_context_from_message("")
        if ctx["strict_categories"] or ctx["kind"] or find_mentioned_pois(request, pois):
            return None
        if _OFF_TOPIC.search(lower):
            return "off_topic"
        if any(ctx[k] != blank[k] for k in ctx if k != "query_text") or (has_history and _is_follow_up(request)):
            return None
        return None if self.recommender.knows_topic(request) else "unknown"

    @staticmethod
    def _notes(ctx: Dict[str, Any], relaxed: Tuple[str, ...], lang: str) -> List[str]:
        vi = lang == "vi"
        notes: List[str] = []
        if "time" in relaxed:
            notes.append(
                "không có địa điểm phù hợp nào mở cửa trong khung giờ này" if vi
                else "no matching venue is open during these hours"
            )
        district = ctx["preferred_district"]
        if "district" in relaxed and district != "all":
            notes.append(
                f"không có kết quả phù hợp ở {_area_label(district, vi)} nên đã mở rộng sang khu khác" if vi
                else f"nothing suitable in {_area_label(district, vi)}, so other areas are included"
            )
        max_cost = ctx["strict_max_cost_vnd"]
        if max_cost is not None and {"cost", "cost_slightly"}.intersection(relaxed):
            notes.append(
                f"không có lựa chọn nào trong mức {_vnd(max_cost, lang)} nên đã nới ngân sách" if vi
                else f"nothing within {_vnd(max_cost, lang)}, so pricier options are included"
            )
        holiday = ctx.get("date") and holiday_on(dt.date.fromisoformat(ctx["date"]))
        if holiday:
            notes.append(
                "hôm đó là dịp lễ, nhiều nơi nghỉ hoặc đổi giờ, bạn nên gọi trước" if vi
                else "it is a public holiday, so many places close or change their hours; call first"
            )
        if "category" in relaxed:
            notes.append("đã mở rộng sang loại hình khác" if vi else "other kinds of venues are included")
        return notes

    @staticmethod
    def _describe(item: Dict[str, Any], lang: str) -> str:
        p, vi = item["poi"], lang == "vi"
        hours = f"{'mở' if vi else 'open'} {_clock(p['open_hour'])}–{_clock(p['close_hour'])}"
        if p["close_hour"] - p["open_hour"] >= 24:
            hours = "mở cả ngày đêm" if vi else "open 24 hours"
        if p["avg_cost_vnd"] == 0:
            cost = "miễn phí" if vi else "free"
        else:
            cost = f"{'khoảng' if vi else 'about'} {_vnd(p['avg_cost_vnd'], lang)}"
        closed = ""
        days = closing_days_text(p.get("week"), lang)
        if days:
            hours += f", {days}"
        if p.get("closed_day"):
            closed = " **(đóng cửa ngày bạn hỏi)**" if vi else " **(closed on the day you asked about)**"
        elif not item["open_in_window"]:
            closed = " **(đóng cửa trong khung giờ bạn hỏi)**" if vi else " **(closed at the time you asked about)**"
        name = p["name"] if vi else p.get("name_en") or p["name"]
        return f"**{name}** ({_area_label(p['ward'], vi)}): {hours}, {cost}{closed}"

    def _local_answer(
        self, ctx: Dict[str, Any], places: List[Dict[str, Any]], notes: List[str], named: int, lang: str
    ) -> Tuple[str, str]:
        """(short introduction, introduction followed by one line per place)."""
        vi = lang == "vi"
        if not places:
            text = _TEXT[lang]["unknown"]
            return text, text
        window = f"{_clock(ctx['start_hour'])}–{_clock(ctx['end_hour'])}"
        conditions = [f"khoảng **{window}**" if vi else f"**{window}**"]
        if ctx.get("date") and ctx["day"] != ("in", 0):
            conditions.insert(0, f"**{_date_text(dt.date.fromisoformat(ctx['date']), lang)}**")
        if ctx["preferred_district"] != "all":
            conditions.append(f"{'ở' if vi else 'in'} **{_area_label(ctx['preferred_district'], vi)}**")
        max_cost = ctx["strict_max_cost_vnd"]
        if max_cost == 0:
            conditions.append("**miễn phí**" if vi else "**free**")
        elif max_cost is not None:
            conditions.append(f"{'tối đa' if vi else 'up to'} **{_vnd(max_cost, lang)}**")

        others = len(places) - named
        if named:
            intro = ". ".join(self._describe(item, lang) for item in places[:named]) + "."
            if ctx.get("date") and any(item["poi"]["week"] is None for item in places[:named]):
                intro += (
                    " Mình chưa rõ ngày nghỉ của nơi này, bạn nên gọi trước." if vi
                    else " I don't know its closing days, so call first."
                )
            if others:
                intro += " Bạn có thể xem thêm:" if vi else " You could also consider:"
        elif vi:
            intro = f"Đi {', '.join(conditions)}, mình gợi ý {others} nơi:"
        else:
            intro = f"For {', '.join(conditions)}, I suggest {others} {'place' if others == 1 else 'places'}:"
        if notes:
            intro += f"\n⚠️ {'Lưu ý' if vi else 'Note'}: {'; '.join(notes)}."
        lines = [f"{i}. {self._describe(item, lang)}." for i, item in enumerate(places[named:], start=1)]
        return intro, "\n".join([intro, *lines])

    def answer(
        self,
        message: str,
        pois: List[Dict[str, Any]],
        lang: str | None = None,
        history: Optional[List[Dict[str, Any]]] = None,
        today: Optional[dt.date] = None,
    ) -> Dict[str, Any]:
        """`today` lets questions such as "thứ hai có mở không" leave out places closed on that day."""
        detected = lang if lang in ("vi", "en") else detect_language(message)
        history = history or []
        request = _strip_social(message)

        kind = self._small_talk(message, request, pois, bool(history))
        if kind:
            text = _TEXT[detected][kind]
            return {
                "reply": text,
                "intro": text,
                "language": detected,
                "parsed_context": parse_context_from_message(request),
                "retrieved_pois": [],
                "relaxed_constraints": [],
                "mode": "small_talk",
            }

        ctx, places, relaxed, named = self.retrieve(request, pois, history, today)
        notes = self._notes(ctx, relaxed, detected)
        written = claude_writer.write_answer(message, detected, places, notes, history)
        if written:
            intro = reply = written
        else:
            intro, reply = self._local_answer(ctx, places, notes, named, detected)
        return {
            "reply": reply,
            "intro": intro,
            "language": detected,
            "parsed_context": ctx,
            "retrieved_pois": places,
            "relaxed_constraints": list(relaxed),
            "mode": "contrastive_rag_claude" if written else "contrastive_rag_local",
        }
