"""Opening days looked up by hand, for places whose OpenStreetMap entry does not state them.

`weekly_hours` is written as in OpenStreetMap (see opening_days.py). A place that closes on some days has
its source here; streets, bridges and the like need none. Where neither this list nor OpenStreetMap tells
the days, they stay "unknown": the app then tells visitors to call first instead of guessing.
Checked on 2026-12-30.
"""

from __future__ import annotations

from typing import Any, Dict

_BOOK_FIRST = {
    "hours_note_vi": "Lịch có thể đổi theo mùa, nên đặt vé trước.",
    "hours_note_en": "The schedule can change with the season, so book ahead.",
}
_BY_PROGRAMME = {
    "hours_note_vi": "Chỉ mở khi có buổi diễn, hãy xem lịch diễn trước khi đi.",
    "hours_note_en": "Only open on performance nights, so check the programme first.",
}

PLACE_HOURS: Dict[str, Dict[str, Any]] = {
    # Night tours
    "curated_001": {
        "weekly_hours": "Fr,Sa 19:00-21:00",
        "hours_source": "https://vietcetera.com/en/reclaiming-the-past-4-immersive-cultural-historical-experiences-in-hanoi-and-saigon-this-season",
        **_BOOK_FIRST,
    },
    "curated_002": {
        "weekly_hours": "Fr,Sa 19:00-21:30",
        "hours_source": "https://vietnamdiscovery.com/vi/hanoi/attractions/imperial-citadel-of-thang-long/",
        **_BOOK_FIRST,
    },
    "curated_003": {
        "weekly_hours": "We,Fr-Su 18:30-22:30",
        "hours_source": "https://doanhnghiephoinhap.vn/du-khach-nguong-mo-tinh-hoa-dao-hoc-qua-tour-dem-van-mieu-quoc-tu-giam-1056.html",
        **_BOOK_FIRST,
    },
    "curated_004": {
        "weekly_hours": "Mo-Th 18:30-22:00",
        "hours_source": "https://vietnamnet.vn/en/creative-show-presents-legend-of-hoan-kiem-lake-2246535.html",
        **_BOOK_FIRST,
    },
    # Theatres
    "curated_005": {
        "weekly_hours": "Mo-Su 15:00-21:30",
        "hours_source": "https://www.vietnamtourism.com/en/thang-long-water-puppet-theatre-in-hanoi-showtimes-tickets-and-how-long-it-lasts",
    },
    "curated_006": _BY_PROGRAMME,
    "curated_056": _BY_PROGRAMME,
    "curated_057": {
        "weekly_hours": "Sa 18:00-22:00",
        "hours_source": "https://mia.vn/cam-nang-du-lich/nha-hat-cheo-ha-noi-20856",
        "hours_note_vi": "Diễn đều tối thứ Bảy, lịch các tối khác đổi theo tháng.",
        "hours_note_en": "Regular shows on Saturday evenings; other nights change every month.",
    },
    # Weekend streets
    "curated_007": {
        "weekly_hours": "Fr 19:00-24:00; Sa,Su 08:00-24:00",
        "hours_source": "https://www.vietnamairlines.com/en/useful-information/travel-guide/pho-di-bo-ha-noi",
        "hours_note_vi": "Ngày khác vẫn dạo quanh hồ được, nhưng xe cộ đi lại bình thường.",
        "hours_note_en": "On other days you can still walk around the lake, but the streets are open to traffic.",
    },
    "curated_009": {
        "weekly_hours": "Fr-Su 18:00-23:30",
        "hours_source": "https://www.vietnamairlines.com/en/useful-information/travel-guide/pho-di-bo-ha-noi",
    },
    "curated_017": {
        "weekly_hours": "Sa,Su 18:00-23:00",
        "hours_source": "https://www.vietnamairlines.com/vn/vi/plan-book/travel/travel-guide/pho-di-bo-trinh-cong-son",
    },
    "curated_025": {
        "weekly_hours": "Sa,Su 18:00-23:00",
        "hours_source": "https://www.vietnamairlines.com/en/useful-information/travel-guide/pho-di-bo-ha-noi",
    },
    "osm_w_11837692": {  # Phố đi bộ hồ Ngọc Khánh
        "weekly_hours": "Fr-Su 18:00-22:00",
        "hours_source": "https://www.vietnamairlines.com/en/useful-information/travel-guide/pho-di-bo-ha-noi",
    },
    # Museums and old houses
    "curated_033": {
        "weekly_hours": "Tu-Su 08:30-17:30",
        "hours_source": "https://vietnamdiscovery.com/vi/hanoi/attractions/vietnam-ethnology-museum/",
    },
    "curated_034": {
        "weekly_hours": "Tu-Su 08:30-17:00",
        "hours_source": "https://vinwonders.com/vi/wonderpedia/news/bao-tang-my-thuat-viet-nam/",
    },
    "curated_052": {
        "weekly_hours": "Mo-Su 08:00-21:00",
        "hours_source": "https://localvietnam.com/hanoi/ma-may-ancient-house/",
        "hours_note_vi": "Có nơi ghi nhà cổ đóng cửa từ 17 giờ, nên gọi trước nếu đi buổi tối.",
        "hours_note_en": "Some guides say it closes at 5 pm, so call first for an evening visit.",
    },
    "curated_054": {"weekly_hours": "Mo-Su 08:00-22:00", "hours_source": "https://vinpearl.com/vi/pho-sach-ha-noi"},
    # Cafés, bars, views
    "curated_013": {"weekly_hours": "Mo-Su 07:00-22:30", "hours_source": "https://www.trvlogue.com/en/cafe-giang-hanoi-egg-coffee-2"},
    "curated_020": {"weekly_hours": "Mo-Su 17:00-00:30", "hours_source": "https://minhjazzvietnam.com/2023/07/06/opening-binh-minh-jazz-club/"},
    "curated_027": {"weekly_hours": "Mo-Su 17:00-23:30", "hours_source": "https://www.klook.com/activity/22529/"},
    "curated_028": {"weekly_hours": "Mo-Su 16:00-24:00", "hours_source": "https://www.panpacific.com/en/hotels-and-resorts/pp-hanoi/dining/the-summit.html"},
    "curated_038": {"weekly_hours": "Mo-Su 16:00-01:00", "hours_source": "https://wanderlog.com/place/details/1077298"},
    # Streets, squares, bridges, lakes and round-the-clock places: nothing there closes for a day
    "curated_008": {"weekly_hours": "Mo-Su 17:00-02:00"},
    "curated_010": {"weekly_hours": "Mo-Su 10:00-03:00"},
    "curated_014": {"weekly_hours": "24/7"},
    "curated_016": {"weekly_hours": "Mo-Su 18:00-22:00"},
    "curated_018": {"weekly_hours": "Mo-Su 22:30-05:00"},
    "curated_019": {"weekly_hours": "24/7"},
    "curated_049": {"weekly_hours": "24/7"},
    "curated_050": {"weekly_hours": "24/7"},
    "curated_055": {"weekly_hours": "24/7"},
}
