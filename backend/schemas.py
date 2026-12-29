"""Pydantic v2 request and response schemas for the Hanoi Night Tourism AI API."""

from __future__ import annotations

from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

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


class POICreate(BaseModel):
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


class POIUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    name_en: Optional[str] = Field(default=None, max_length=200)
    category: Optional[CategoryType] = None
    address: Optional[str] = Field(default=None, max_length=260)
    lat: Optional[float] = Field(default=None, ge=20.90, le=21.15)
    lon: Optional[float] = Field(default=None, ge=105.70, le=105.98)
    open_hour: Optional[float] = Field(default=None, ge=0.0, le=24.0)
    close_hour: Optional[float] = Field(default=None, ge=0.5, le=30.0)
    is_night_economy: Optional[bool] = None
    avg_cost_vnd: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    duration_min: Optional[int] = Field(default=None, ge=15, le=240)
    rating: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    indoor: Optional[bool] = None
    tags: Optional[List[TagType]] = Field(default=None, max_length=20)
    description_vi: Optional[str] = Field(default=None, max_length=1500)
    description_en: Optional[str] = Field(default=None, max_length=1500)


class RecommendRequest(BaseModel):
    query_text: str = Field(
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


class OptimizeItineraryRequest(BaseModel):
    query_text: str = Field(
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


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=6000)
    poi_ids: List[str] = Field(default_factory=list, max_length=10)  # places shown with an answer


class ChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    message: str = Field(..., min_length=2, max_length=800)
    lang: Optional[Literal["vi", "en"]] = None
    history: List[ChatTurn] = Field(default_factory=list, max_length=20)  # oldest first
