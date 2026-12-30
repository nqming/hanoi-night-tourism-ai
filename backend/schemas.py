"""Pydantic v2 request and response schemas for the Hanoi Night Tourism AI API."""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, List, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from data.opening_days import parse_week
from ml.features import plain_text

CategoryType = Literal[
    "heritage_night",
    "culture_art",
    "walking_market",
    "night_food",
    "nightlife_cafe",
    "scenic_view",
    "daytime_heritage",
]

TagType = Annotated[str, Field(min_length=1, max_length=60)]

CompanionType = Literal["solo", "couple", "friends", "family"]
WeatherType = Literal["clear", "cool", "rainy"]
TransportType = Literal["walk", "motorbike", "car"]
VisitDate = Annotated[Optional[dt.date], Field(description="Day of the visit; without it, opening days are ignored")]


def _readable_week(text: Optional[str]) -> Optional[str]:
    if text and parse_week(text) is None:
        raise ValueError("Lịch mở cửa phải viết như trên OpenStreetMap, ví dụ: Tu-Su 08:00-17:00.")
    return text


WeeklyHours = Annotated[
    Optional[str],
    Field(max_length=300, description="As in OpenStreetMap, e.g. 'Tu-Su 08:00-17:00'; empty: days unknown"),
    AfterValidator(_readable_week),
]


VisitorText = Annotated[str, AfterValidator(plain_text)]


class RequestModel(BaseModel):
    @field_validator("*")
    @classmethod
    def no_null_character(cls, value: Any) -> Any:
        """PostgreSQL cannot store it, and no keyboard types it."""
        if any("\x00" in text for text in (value if isinstance(value, list) else [value]) if isinstance(text, str)):
            raise ValueError("null characters are not allowed")
        return value


class POICreate(RequestModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=2, max_length=200)
    name_en: Optional[str] = Field(default=None, max_length=200)
    category: CategoryType = "heritage_night"
    # Street part only: the server adds the ward, which it looks up from the coordinates
    address: str = Field(default="", max_length=260)
    lat: float = Field(..., ge=20.90, le=21.15)
    lon: float = Field(..., ge=105.70, le=105.98)
    open_hour: float = Field(default=18.0, ge=0.0, le=24.0)
    close_hour: float = Field(default=23.0, ge=0.5, le=30.0)
    weekly_hours: WeeklyHours = None
    is_night_economy: bool = True
    avg_cost_vnd: int = Field(default=100000, ge=0, le=10_000_000)
    duration_min: int = Field(default=60, ge=15, le=240)
    # Left empty unless the admin has a real source
    rating: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    review_count: Optional[int] = Field(default=None, ge=0)
    indoor: bool = False
    tags: List[TagType] = Field(default_factory=list, max_length=20)
    description_vi: str = Field(default="Điểm trải nghiệm du lịch đêm tại Hà Nội.", max_length=1500)
    description_en: str = Field(default="Hanoi night tourism destination.", max_length=1500)


class POIUpdate(RequestModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    name_en: Optional[str] = Field(default=None, max_length=200)
    category: Optional[CategoryType] = None
    address: Optional[str] = Field(default=None, max_length=260)
    lat: Optional[float] = Field(default=None, ge=20.90, le=21.15)
    lon: Optional[float] = Field(default=None, ge=105.70, le=105.98)
    open_hour: Optional[float] = Field(default=None, ge=0.0, le=24.0)
    close_hour: Optional[float] = Field(default=None, ge=0.5, le=30.0)
    weekly_hours: WeeklyHours = None
    is_night_economy: Optional[bool] = None
    avg_cost_vnd: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    duration_min: Optional[int] = Field(default=None, ge=15, le=240)
    rating: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    indoor: Optional[bool] = None
    tags: Optional[List[TagType]] = Field(default=None, max_length=20)
    description_vi: Optional[str] = Field(default=None, max_length=1500)
    description_en: Optional[str] = Field(default=None, max_length=1500)


class RecommendRequest(RequestModel):
    query_text: VisitorText = Field(
        default="khám phá tour đêm di tích văn hóa và ẩm thực phố cổ Hà Nội",
        max_length=500,
    )
    start_hour: float = Field(default=18.0, ge=6.0, le=28.0)
    end_hour: float = Field(default=23.5, ge=7.0, le=30.0)
    budget_vnd: int = Field(default=500000, ge=0, le=20_000_000)
    companion: CompanionType = "friends"
    weather: WeatherType = "clear"
    preferred_categories: List[CategoryType] = Field(
        default_factory=list, description="Leave empty to use the kinds of places named in query_text"
    )
    preferred_district: str = "all"
    top_k: int = Field(default=10, ge=1, le=50)
    only_night_economy: bool = False
    enforce_open_window: bool = False
    date: VisitDate = None


class OptimizeItineraryRequest(RequestModel):
    query_text: VisitorText = Field(
        default="trải nghiệm di sản đêm, ẩm thực đường phố và không gian văn hóa Hà Nội",
        max_length=500,
    )
    start_hour: float = Field(default=17.5, ge=6.0, le=28.0)
    end_hour: float = Field(default=23.0, ge=7.0, le=30.0)
    budget_vnd: int = Field(default=500000, ge=50000, le=20_000_000)
    max_stops: int = Field(default=4, ge=1, le=8)
    companion: CompanionType = "friends"
    weather: WeatherType = "clear"
    preferred_categories: List[CategoryType] = Field(
        default_factory=list, description="Leave empty to use the kinds of places named in query_text"
    )
    preferred_district: str = "all"
    transport_mode: TransportType = "motorbike"
    start_lat: float = Field(default=21.0313, ge=20.90, le=21.15)
    start_lon: float = Field(default=105.8520, ge=105.70, le=105.98)
    only_night_economy: bool = False
    date: VisitDate = None
    stop_ids: List[str] = Field(
        default_factory=list, max_length=8, description="Plan exactly these places instead of choosing them"
    )
    keep_order: bool = Field(default=False, description="Visit stop_ids in the given order")


class StopOptionsRequest(OptimizeItineraryRequest):
    stop_ids: List[str] = Field(..., min_length=1, max_length=8)
    replace_id: Optional[str] = Field(default=None, description="The stop to replace; empty to add one more")


class ReportCreate(RequestModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    poi_id: str = Field(..., min_length=1, max_length=80)
    kind: Literal["closed", "hours", "location", "other"]
    note: str = Field(default="", max_length=300)


class ChatTurn(RequestModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=6000)
    poi_ids: List[str] = Field(default_factory=list, max_length=10)  # places shown with an answer


class ChatRequest(RequestModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: VisitorText = Field(..., min_length=2, max_length=800)
    lang: Optional[Literal["vi", "en"]] = None
    history: List[ChatTurn] = Field(default_factory=list, max_length=20)  # oldest first
