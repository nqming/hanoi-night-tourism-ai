"""FastAPI application for Hanoi Smart Tourism & Night Economy AI Platform.

Run locally:
    uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.schemas import (
    ChatRequest,
    OptimizeItineraryRequest,
    POICreate,
    POIUpdate,
    RecommendRequest,
    ReportCreate,
    StopOptionsRequest,
)
from backend.protection import Protection, RateLimit, invalid_request, visitor_of
from backend.reports import PostgresReportStorage, ReportStorage, TooManyReports
from backend.storage import PostgresPOIStorage, StorageWriteError, create_storage
from data.opening_days import holiday_on, on_date, open_on, same_hours_text, tour_day, week_of, with_week
from data.wards import in_area, place_fields
from ml.features import strip_accents
from ml.inference import ContrastiveRecommender
from ml.optimizer import optimize_itinerary, schedule_stops, stop_options
from ml.rag_assistant import RAGTourismAssistant, categories_from_text

logger = logging.getLogger(__name__)

FRONTEND_DIR = ROOT_DIR / "frontend"
CRAWL_REPORT_PATH = ROOT_DIR / "data" / "processed" / "crawl_report.json"

app = FastAPI(
    title="Hanoi Night-Tourism AI Platform",
    description=(
        "Hệ thống du lịch thông minh và kinh tế đêm tại Hà Nội tích hợp "
        "Two-Tower Contrastive Learning (PyTorch), Tối ưu hóa lộ trình có khung thời gian (TOPTW) "
        "và Trợ lý ảo RAG đa ngôn ngữ."
    ),
    version="1.0.0",
)

# The bundled frontend is same-origin, so cross-origin access stays off unless explicitly allowed,
# e.g. ALLOWED_ORIGINS="https://my-site.vn,https://admin.my-site.vn"
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-Admin-Key"],
    )

app.add_middleware(Protection)
app.add_exception_handler(RequestValidationError, invalid_request)

# Initialize stateful services
storage = create_storage()
reports = PostgresReportStorage(storage) if isinstance(storage, PostgresPOIStorage) else ReportStorage()
report_limit = RateLimit(per_visitor=6, total=100, seconds=600)
ai_limit = RateLimit(per_visitor=60, total=300, seconds=60)  # every answer takes real computing time
admin_limit = RateLimit(per_visitor=10, total=1000, seconds=600)  # wrong keys only
recommender = ContrastiveRecommender()
# The saved .npz only reflects the data at training time; re-encode so that POIs edited or
# added since then are not ranked with stale vectors after a restart.
recommender.refresh_poi_embeddings(storage.list_all())
assistant = RAGTourismAssistant(recommender)


@app.exception_handler(StorageWriteError)
def storage_write_failed(_request: Request, exc: StorageWriteError) -> JSONResponse:
    logger.error("Cannot save POI change: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Máy chủ không ghi được dữ liệu nên thay đổi chưa được lưu."},
    )


def limit_ai_use(request: Request) -> None:
    if not ai_limit.allow(visitor_of(request)):
        raise HTTPException(
            status_code=429,
            detail="Bạn gửi quá nhiều yêu cầu, hãy đợi một phút rồi thử lại.",
            headers={"Retry-After": "60"},
        )


def require_admin(request: Request, x_admin_key: Optional[str] = Header(default=None)) -> None:
    """Guard write endpoints. Fails closed when ADMIN_API_KEY is not configured."""
    expected = os.getenv("ADMIN_API_KEY", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Chức năng quản trị đang tắt. Hãy đặt biến môi trường ADMIN_API_KEY trên máy chủ.",
        )
    visitor = visitor_of(request)
    if admin_limit.reached(visitor):  # before looking at the key: a right guess must not stand out
        raise HTTPException(status_code=429, detail="Nhập sai khóa quá nhiều lần, hãy thử lại sau 10 phút.")
    if not x_admin_key or not secrets.compare_digest(x_admin_key.encode(), expected.encode()):
        if x_admin_key:
            admin_limit.allow(visitor)
        raise HTTPException(status_code=401, detail="Khóa quản trị không đúng hoặc bị thiếu.")


def locate(poi: Dict[str, Any]) -> Dict[str, Any]:
    fields = place_fields(poi)
    if not fields:
        raise HTTPException(status_code=422, detail="Vị trí này nằm ngoài Hà Nội.")
    return {**poi, **fields}


def ensure_valid_schedule(open_hour: float, close_hour: float, duration_min: int) -> None:
    if close_hour <= open_hour:
        raise HTTPException(
            status_code=400,
            detail="Giờ đóng cửa phải lớn hơn giờ mở cửa (với giờ qua đêm, nhập 24 + giờ, ví dụ 26.0 = 02:00 sáng).",
        )
    if (close_hour - open_hour) * 60 < duration_min:
        raise HTTPException(
            status_code=400,
            detail="Thời lượng tham quan dài hơn thời gian mở cửa nên không thể xếp vào lịch trình.",
        )


@app.get("/api/health", tags=["System"])
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "hanoi-night-tourism-ai",
        "model": "Two-Tower Contrastive Learning (PyTorch InfoNCE)",
        "total_pois": len(storage.list_all()),
        "storage": storage.backend,
        "temperature": round(recommender.model.temperature, 4),
    }


def _search_text(poi: Dict[str, Any]) -> str:
    fields = ("name", "name_en", "address", "ward", "district", "description_vi", "description_en")
    parts = [str(poi.get(f) or "") for f in fields] + list(poi.get("tags", []))
    return unicodedata.normalize("NFC", "\n".join(parts)).lower()


@app.get("/api/pois", tags=["POIs & Night Economy Management"])
def list_pois(
    category: Optional[str] = Query(default=None),
    district: Optional[str] = Query(default=None),
    night_only: bool = Query(default=False),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=5000),
) -> Dict[str, Any]:
    pois = storage.list_all()
    if category and category != "all":
        pois = [p for p in pois if p["category"] == category]
    if district:
        pois = [p for p in pois if in_area(p, district)]
    if night_only:
        pois = [p for p in pois if p.get("is_night_economy")]
    needle = unicodedata.normalize("NFC", q or "").strip().lower()
    needle = re.sub(r"^(quận|quan)\s+(?=(hoàn|hoan|ba|tây|tay|đống|dong|hai|cầu|cau) )", "", needle)  # former districts
    if needle:
        texts = [(p, _search_text(p)) for p in pois]
        exact = [p for p, text in texts if needle in text]
        # Typed without accents ("ho guom"): also match accented text, after the literal matches
        folded = (
            [p for p, text in texts if needle not in text and needle in strip_accents(text)]
            if strip_accents(needle) == needle
            else []
        )
        pois = exact + folded
    return {"total": len(pois), "items": [with_week(p) for p in pois[:limit]]}


@app.get("/api/pois/{poi_id}", tags=["POIs & Night Economy Management"])
def get_poi(poi_id: str) -> Dict[str, Any]:
    poi = storage.get(poi_id)
    if not poi:
        raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm.")
    return with_week(poi)


@app.post(
    "/api/pois",
    tags=["POIs & Night Economy Management"],
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def create_poi(payload: POICreate) -> Dict[str, Any]:
    ensure_valid_schedule(payload.open_hour, payload.close_hour, payload.duration_min)
    created = storage.create(locate({**payload.model_dump(), "id": ""}))
    # Immediately project the new POI into the Contrastive Learning embedding space (Zero-Shot Cold Start!)
    recommender.encode_single_poi(created)
    return {"message": "Đã thêm điểm đến và cập nhật vector Contrastive Embedding thành công.", "poi": created}


@app.put(
    "/api/pois/{poi_id}",
    tags=["POIs & Night Economy Management"],
    dependencies=[Depends(require_admin)],
)
def update_poi(poi_id: str, payload: POIUpdate) -> Dict[str, Any]:
    existing = storage.get(poi_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm để cập nhật.")
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    schedule_fields = ("open_hour", "close_hour", "duration_min")
    if any(k in updates for k in schedule_fields):
        ensure_valid_schedule(*(updates.get(k, existing[k]) for k in schedule_fields))
    if {"open_hour", "close_hour"} & updates.keys() and "weekly_hours" not in updates:
        week = week_of(existing)  # new hours, same days
        if week:
            hours = [updates.get(k, existing[k]) for k in ("open_hour", "close_hour")]
            updates["weekly_hours"] = same_hours_text([d for d in range(7) if week[d]], *hours)
    if any(k in updates for k in ("lat", "lon", "address")):
        moved = locate({**existing, **updates})
        updates.update({k: moved[k] for k in ("ward", "district", "address")})
    updated = storage.update(poi_id, updates)
    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm để cập nhật.")
    recommender.encode_single_poi(updated)
    return {"message": "Đã cập nhật điểm đến và làm mới vector AI.", "poi": with_week(updated)}


@app.delete(
    "/api/pois/{poi_id}",
    tags=["POIs & Night Economy Management"],
    dependencies=[Depends(require_admin)],
)
def delete_poi(poi_id: str) -> Dict[str, Any]:
    ok = storage.delete(poi_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm để xóa.")
    recommender.remove_poi(poi_id)
    return {"message": "Đã xóa điểm đến khỏi hệ thống.", "deleted_id": poi_id}


@app.post("/api/recommend", tags=["AI Contrastive Recommendation"], dependencies=[Depends(limit_ai_use)])
def recommend_pois(req: RecommendRequest) -> Dict[str, Any]:
    if req.end_hour <= req.start_hour:
        raise HTTPException(status_code=400, detail="Giờ kết thúc phải lớn hơn giờ bắt đầu.")
    req.preferred_categories = req.preferred_categories or categories_from_text(req.query_text)
    pois = open_on(storage.list_all(), req.date, req.start_hour, req.end_hour)
    results = recommender.recommend(
        ctx=req.model_dump(),
        pois=pois,
        top_k=req.top_k,
        enforce_open_window=req.enforce_open_window,
        only_night_economy=req.only_night_economy,
    )
    return {
        "model": "Two-Tower Contrastive Learning (InfoNCE)",
        "query": req.model_dump(),
        "total_returned": len(results),
        "recommendations": results,
    }


def rank(req: OptimizeItineraryRequest, pois: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every place with its score; the optimizer drops infeasible venues before truncating."""
    return recommender.recommend(
        ctx=req.model_dump(), pois=pois, top_k=len(pois), only_night_economy=req.only_night_economy
    )


def chosen_stops(req: OptimizeItineraryRequest, pois: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The scored places of `stop_ids`, in that order. Places deleted since then are skipped."""
    by_id = {p["id"]: p for p in pois}
    chosen = [by_id[i] for i in dict.fromkeys(req.stop_ids) if i in by_id]
    if not chosen:
        raise HTTPException(status_code=404, detail="Các điểm dừng này không còn trong dữ liệu.")
    if req.date:
        chosen = [on_date(p, req.date, req.start_hour, req.end_hour) for p in chosen]
    ranked = recommender.recommend(ctx=req.model_dump(), pois=chosen, top_k=len(chosen), include_minor=True)
    entries = {e["poi"]["id"]: e for e in ranked}
    return [entries[p["id"]] for p in chosen]


def with_day_notes(req: OptimizeItineraryRequest, plan: Dict[str, Any], pois: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Tell which places would have suited better than a chosen stop but are closed on that day."""
    closed: List[Dict[str, Any]] = []
    stops = plan["optimized"]["stops"]
    if req.date and stops:
        shut = [
            p for p in pois
            if in_area(p, req.preferred_district) and on_date(p, req.date, req.start_hour, req.end_hour).get("closed_day")
        ]
        weakest = min(s["score"] for s in stops)
        in_time = recommender.recommend(
            ctx=req.model_dump(), pois=shut, top_k=3, enforce_open_window=True, only_night_economy=req.only_night_economy
        )
        closed = [with_week(e["poi"]) for e in in_time if e["score"] > weakest]
    return {
        **plan,
        "closed_that_day": closed,
        "holiday": req.date and holiday_on(req.date),
        "missing_ids": [],
    }


@app.post("/api/optimize-itinerary", tags=["TOPTW Itinerary Optimization"], dependencies=[Depends(limit_ai_use)])
def optimize_trip(req: OptimizeItineraryRequest) -> Dict[str, Any]:
    if req.end_hour <= req.start_hour:
        raise HTTPException(status_code=400, detail="Giờ kết thúc phải lớn hơn giờ bắt đầu.")
    req.preferred_categories = req.preferred_categories or categories_from_text(req.query_text)
    everywhere = storage.list_all()
    pois = open_on(everywhere, req.date, req.start_hour, req.end_hour)
    if req.stop_ids:
        chosen = chosen_stops(req, everywhere)
        plan = schedule_stops(
            chosen,
            rank(req, pois),
            pois,
            start_hour=req.start_hour,
            end_hour=req.end_hour,
            budget_vnd=req.budget_vnd,
            transport_mode=req.transport_mode,
            start_lat=req.start_lat,
            start_lon=req.start_lon,
            keep_order=req.keep_order,
        )
        found = {e["poi"]["id"] for e in chosen}
        return {
            **plan,
            "district_relaxed": False,
            "closed_that_day": [],
            "holiday": req.date and holiday_on(req.date),
            "missing_ids": [i for i in req.stop_ids if i not in found],
        }

    def solve(candidate_pois: List[Dict[str, Any]]) -> Dict[str, Any]:
        return optimize_itinerary(
            ranked_candidates=rank(req, candidate_pois),
            all_pois=pois,
            start_hour=req.start_hour,
            end_hour=req.end_hour,
            budget_vnd=req.budget_vnd,
            max_stops=req.max_stops,
            transport_mode=req.transport_mode,
            start_lat=req.start_lat,
            start_lon=req.start_lon,
            weather=req.weather,
            preferred_categories=req.preferred_categories,
        )

    if req.preferred_district == "all":
        return with_day_notes(req, {**solve(pois), "district_relaxed": False}, everywhere)

    # A chosen area is a hard filter; the optimizer's distance penalty would otherwise pull
    # the route back towards the start point. Only widen the search if nothing there is feasible.
    result = solve([p for p in pois if in_area(p, req.preferred_district)])
    if result["optimized"]["stops"]:
        return with_day_notes(req, {**result, "district_relaxed": False}, everywhere)
    return with_day_notes(req, {**solve(pois), "district_relaxed": True}, everywhere)


@app.post("/api/stop-options", tags=["TOPTW Itinerary Optimization"], dependencies=[Depends(limit_ai_use)])
def list_stop_options(req: StopOptionsRequest) -> Dict[str, Any]:
    """Places that can take the place of a stop, or be added, without breaking the itinerary."""
    if req.end_hour <= req.start_hour:
        raise HTTPException(status_code=400, detail="Giờ kết thúc phải lớn hơn giờ bắt đầu.")
    req.preferred_categories = req.preferred_categories or categories_from_text(req.query_text)
    everywhere = storage.list_all()
    chosen = chosen_stops(req, everywhere)
    if req.replace_id and req.replace_id not in {e["poi"]["id"] for e in chosen}:
        raise HTTPException(status_code=404, detail="Điểm dừng này không có trong lịch trình.")
    options = stop_options(
        chosen,
        rank(req, open_on(everywhere, req.date, req.start_hour, req.end_hour)),
        start_hour=req.start_hour,
        end_hour=req.end_hour,
        budget_vnd=req.budget_vnd,
        transport_mode=req.transport_mode,
        start_lat=req.start_lat,
        start_lon=req.start_lon,
        weather=req.weather,
        replace_id=req.replace_id,
    )
    return {"options": options}


@app.post("/api/chat", tags=["Bilingual RAG AI Assistant"], dependencies=[Depends(limit_ai_use)])
def chat_assistant(req: ChatRequest) -> Dict[str, Any]:
    pois = storage.list_all()
    history = [turn.model_dump() for turn in req.history]
    return assistant.answer(message=req.message, pois=pois, lang=req.lang, history=history, today=tour_day())


@app.post("/api/reports", tags=["Visitor reports"], status_code=201)
def create_report(payload: ReportCreate, request: Request) -> Dict[str, Any]:
    if not storage.get(payload.poi_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm.")
    if not report_limit.allow(visitor_of(request)):
        raise HTTPException(status_code=429, detail="Bạn đã gửi nhiều báo cáo, hãy thử lại sau ít phút.")
    try:
        reports.add(payload.poi_id, payload.kind, payload.note)
    except TooManyReports:
        raise HTTPException(status_code=429, detail="Đang có quá nhiều báo cáo chờ xử lý, hãy thử lại sau.") from None
    return {"message": "Cảm ơn bạn, người quản trị sẽ kiểm tra."}


@app.get("/api/reports", tags=["Visitor reports"], dependencies=[Depends(require_admin)])
def list_reports() -> Dict[str, Any]:
    pois = {p["id"]: with_week(p) for p in storage.list_all()}
    return {"items": [{**r, "poi": pois.get(r["poi_id"])} for r in reports.list_open()]}


@app.delete("/api/reports/{report_id}", tags=["Visitor reports"], dependencies=[Depends(require_admin)])
def resolve_report(report_id: int) -> Dict[str, Any]:
    if not reports.resolve(report_id):
        raise HTTPException(status_code=404, detail="Báo cáo này đã được xử lý.")
    return {"message": "Đã đánh dấu là xử lý xong."}


@app.get("/api/metrics", tags=["Analytics & Evaluation"])
def get_metrics() -> Dict[str, Any]:
    crawl_report = {}
    if CRAWL_REPORT_PATH.exists():
        with CRAWL_REPORT_PATH.open("r", encoding="utf-8") as f:
            crawl_report = json.load(f)
    return {
        "model_evaluation": recommender.load_metrics(),
        "dataset_stats": storage.stats(),
        "crawl_report": crawl_report,
    }


# Serve static Frontend assets cleanly
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(str(index_path))
