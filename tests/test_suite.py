"""Comprehensive unit and integration tests for Hanoi Night-Tourism AI Platform.

Compatible with both `pytest` (CI/CD) and built-in `python -m unittest`.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import io
import json
import os
import random
import re
import runpy
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import quote

import httpx
import numpy as np
import torch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.pop("DATABASE_URL", None)  # tests must never touch a real database
for _name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "CLAUDE_MODEL", "CLAUDE_DAILY_LIMIT"):
    os.environ.pop(_name, None)  # nor make paid Claude calls

import backend.main as backend_main
import backend.reports as backend_reports
from backend.protection import RateLimit
import data.crawl_hanoi_pois as crawler
from backend.main import app
from backend.storage import DEFAULT_POIS_PATH, POIStorage, PostgresPOIStorage, StorageWriteError, apply_changes
from data.opening_days import holiday_on, on_date, parse_week, tour_day, week_of
from data.wards import find_ward
from ml.evaluate_independent import evaluate
from ml.model import TwoTowerContrastiveNet, contrastive_infonce_loss
from ml import claude_writer, rag_assistant
from ml.inference import poi_open_overlap
from ml.optimizer import effective_open_window, format_hour, optimize_itinerary, simulate_sequence
from ml.rag_assistant import categories_from_text, parse_context_from_message

ADMIN_KEY = "test-admin-key"
ADMIN_HEADERS = {"X-Admin-Key": ADMIN_KEY}


def setUpModule() -> None:
    """These tests make more calls than one visitor may; test_cases.py checks the limits themselves."""
    for limit in (backend_main.ai_limit, backend_main.admin_limit):
        limit.reset()
        raised = mock.patch.multiple(limit, per_visitor=10**9, total=10**9)
        raised.start()
        unittest.addModuleCleanup(raised.stop)


def _asgi_request(method: str, url: str, **kwargs) -> httpx.Response:
    async def _run() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.request(method, url, **kwargs)

    return asyncio.run(_run())


class TestDataIntegrity(unittest.TestCase):
    def test_crawled_pois_schema_and_hanoi_bounds(self) -> None:
        pois_path = ROOT_DIR / "data" / "processed" / "hanoi_pois.json"
        self.assertTrue(pois_path.exists(), "hanoi_pois.json must exist")
        with pois_path.open("r", encoding="utf-8") as f:
            pois = json.load(f)
        self.assertGreaterEqual(len(pois), 200)
        night_count = sum(1 for p in pois if p.get("is_night_economy"))
        self.assertGreater(night_count, 180)
        for p in pois:
            self.assertIn("id", p)
            self.assertIn("name", p)
            self.assertGreaterEqual(p["lat"], 20.90)
            self.assertLessEqual(p["lat"], 21.15)
            self.assertGreaterEqual(p["lon"], 105.70)
            self.assertLessEqual(p["lon"], 105.98)
            self.assertGreater(p["close_hour"], p["open_hour"])
            if p["source"] == "osm":  # OSM has no reviews, so any rating would be invented
                self.assertIsNone(p["rating"])
                self.assertIsNone(p["review_count"])

    def test_evaluation_wordings_are_not_in_training(self) -> None:
        path = ROOT_DIR / "data" / "processed" / "training_pairs.json"
        samples = json.loads(path.read_text(encoding="utf-8"))["samples"]
        from data.generate_training_pairs import PERSONAS

        wordings = [q for persona in PERSONAS for q in persona["queries"]]
        used = {
            split: {w for w in wordings for s in samples if s["split"] == split and s["context"]["query_text"].startswith(w)}
            for split in ("train", "val", "test")
        }
        self.assertTrue(all(used.values()))
        self.assertFalse(used["train"] & (used["val"] | used["test"]))
        self.assertFalse(used["val"] & used["test"])


class TestIndependentBenchmark(unittest.TestCase):
    def test_assistant_beats_keyword_search_on_real_questions(self) -> None:
        report = evaluate(backend_main.recommender, backend_main.storage.list_all())["results"]
        self.assertGreaterEqual(report["full_assistant"]["hit_at_4"], 0.8)
        self.assertGreater(report["full_assistant"]["ndcg_at_4"], report["tfidf_content_baseline"]["ndcg_at_4"])

    def test_itinerary_follows_the_description(self) -> None:
        body = _asgi_request(
            "POST", "/api/optimize-itinerary", json={"query_text": "xem múa rối nước", "start_hour": 17.5, "end_hour": 23}
        ).json()
        self.assertIn("curated_005", [s["poi"]["id"] for s in body["optimized"]["stops"]])


class TestStorageBackends(unittest.TestCase):
    def test_apply_changes(self) -> None:
        base = [{"id": "a", "v": 1}, {"id": "b", "v": 1}, {"id": "c", "v": 1}]
        changes = [("b", {"id": "b", "v": 2}), ("c", None), ("new1", {"id": "new1"}), ("gone", None), ("new2", {"id": "new2"})]
        self.assertEqual(
            apply_changes(base, changes), [{"id": "new2"}, {"id": "new1"}, {"id": "a", "v": 1}, {"id": "b", "v": 2}]
        )

    @unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "needs a disposable Postgres in TEST_DATABASE_URL")
    def test_postgres_changes_survive_a_restart(self) -> None:
        import psycopg

        url = os.environ["TEST_DATABASE_URL"]

        def drop_table() -> None:
            with psycopg.connect(url) as conn:
                conn.execute("DROP TABLE IF EXISTS poi_changes")

        self.addCleanup(drop_table)
        before = DEFAULT_POIS_PATH.read_bytes()
        first = PostgresPOIStorage(url)
        place = {"category": "night_food", "lat": 21.0245, "lon": 105.8415}
        created = first.create({"name": "Quán 'thử'", "ward": "Phường Cửa Nam", **place})
        # Saved before the ward reform: it gets its ward when the server starts
        older = first.create({"name": "Quán cũ", "district": "Hoàn Kiếm", "address": "1 Nam Ngư, Hoàn Kiếm, Hà Nội", **place})
        first.update("curated_001", {"avg_cost_vnd": 1})
        first.delete("curated_002")

        restarted = PostgresPOIStorage(url)
        self.assertEqual([p["id"] for p in restarted.list_all()], [p["id"] for p in first.list_all()])
        self.assertEqual(restarted.get(created["id"]), created)
        self.assertEqual(restarted.get(older["id"])["ward"], "Phường Cửa Nam")
        self.assertEqual(restarted.get(older["id"])["address"], "1 Nam Ngư, Phường Cửa Nam, Hà Nội")
        self.assertEqual(restarted.get("curated_001")["avg_cost_vnd"], 1)
        self.assertIsNone(restarted.get("curated_002"))
        self.assertEqual(DEFAULT_POIS_PATH.read_bytes(), before)

        restarted._database_url = "postgresql://x:y@127.0.0.1:1/none"
        with self.assertRaises(StorageWriteError):
            restarted.delete("curated_003")
        self.assertIsNotNone(restarted.get("curated_003"))

    @unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "needs a disposable Postgres in TEST_DATABASE_URL")
    def test_postgres_reports_survive_a_restart(self) -> None:
        import psycopg

        url = os.environ["TEST_DATABASE_URL"]

        def drop_table() -> None:
            with psycopg.connect(url) as conn:
                conn.execute("DROP TABLE IF EXISTS poi_reports")

        self.addCleanup(drop_table)
        pois = PostgresPOIStorage(url)
        first = backend_reports.PostgresReportStorage(pois)
        first.add("curated_001", "hours", "nghỉ 'thứ Hai'")
        first.add("curated_002", "closed", "")
        restarted = backend_reports.PostgresReportStorage(PostgresPOIStorage(url))
        items = restarted.list_open()
        self.assertEqual([(r["poi_id"], r["kind"], r["note"]) for r in items],
                         [("curated_002", "closed", ""), ("curated_001", "hours", "nghỉ 'thứ Hai'")])
        self.assertIsNotNone(dt.datetime.fromisoformat(items[0]["created_at"]).tzinfo)
        with mock.patch.object(backend_reports, "MAX_OPEN_REPORTS", 2), self.assertRaises(backend_reports.TooManyReports):
            restarted.add("curated_001", "other", "")
        self.assertTrue(restarted.resolve(items[0]["id"]))
        self.assertFalse(restarted.resolve(items[0]["id"]))
        self.assertEqual(len(first.list_open()), 1)


class TestContrastiveModel(unittest.TestCase):
    def test_two_tower_forward_and_infonce_loss(self) -> None:
        torch.manual_seed(0)
        model = TwoTowerContrastiveNet(context_dim=32, poi_dim=28, hidden_dim=64, embed_dim=16)
        ctx_x = torch.randn(16, 32)
        pos_x = torch.randn(16, 28)
        neg_x = torch.randn(16, 28)

        u, v_pos, v_neg, scale = model(ctx_x, pos_x, neg_x)
        self.assertEqual(u.shape, (16, 16))
        self.assertEqual(v_pos.shape, (16, 16))
        self.assertIsNotNone(v_neg)
        assert v_neg is not None
        self.assertEqual(v_neg.shape, (16, 16))

        # Check L2 unit normalization of embeddings
        u_norms = torch.norm(u, dim=-1)
        self.assertTrue(torch.allclose(u_norms, torch.ones_like(u_norms), atol=1e-4))

        loss_initial = contrastive_infonce_loss(u, v_pos, v_neg, scale)
        self.assertGreater(float(loss_initial.item()), 0.0)

        # Verify 5 gradient steps decrease InfoNCE loss on fixed batch
        opt = torch.optim.Adam(model.parameters(), lr=1e-2)
        for _ in range(5):
            opt.zero_grad()
            u2, vp2, vn2, s2 = model(ctx_x, pos_x, neg_x)
            loss = contrastive_infonce_loss(u2, vp2, vn2, s2)
            loss.backward()
            opt.step()
        self.assertLess(float(loss.item()), float(loss_initial.item()))

    def test_saved_checkpoint_metrics_beat_baselines(self) -> None:
        metrics_path = ROOT_DIR / "ml" / "checkpoints" / "metrics.json"
        self.assertTrue(metrics_path.exists(), "Trained checkpoint metrics.json must exist")
        with metrics_path.open("r", encoding="utf-8") as f:
            metrics = json.load(f)
        bench = metrics["benchmark_comparison"]
        cl_ndcg = bench["two_tower_contrastive_learning"]["ndcg_at_10"]
        tfidf_ndcg = bench["tfidf_content_baseline"]["ndcg_at_10"]
        pop_ndcg = bench["popularity_baseline"]["ndcg_at_10"]
        self.assertGreater(cl_ndcg, tfidf_ndcg)
        self.assertGreater(cl_ndcg, pop_ndcg)


class TestTOPTWOptimizer(unittest.TestCase):
    def test_overnight_time_windows_and_budget_enforced(self) -> None:
        pois_path = ROOT_DIR / "data" / "processed" / "hanoi_pois.json"
        with pois_path.open("r", encoding="utf-8") as f:
            pois = json.load(f)

        # Build mock ranked candidates
        ranked = [
            {
                "poi": p,
                "cosine_similarity": 0.65 if p["is_night_economy"] else 0.1,
                "match_percent": 85.0 if p["is_night_economy"] else 40.0,
                "reasons": ["Test"],
            }
            for p in pois[:35]
        ]

        budget = 400000
        res = optimize_itinerary(
            ranked_candidates=ranked,
            all_pois=pois,
            start_hour=21.0,
            end_hour=26.0,  # 02:00 AM next day!
            budget_vnd=budget,
            max_stops=4,
            transport_mode="motorbike",
        )
        opt = res["optimized"]
        self.assertGreaterEqual(opt["summary"]["stop_count"], 2)
        self.assertLessEqual(opt["summary"]["total_cost_vnd"], budget)
        # Ensure timestamps are strictly monotonic
        prev_dep = 21.0
        for stop in opt["stops"]:
            self.assertGreaterEqual(stop["arrival_hour"], prev_dep - 0.01)
            self.assertGreater(stop["departure_hour"], stop["arrival_hour"])
            prev_dep = stop["departure_hour"]

    def test_no_backtracking_to_start_location(self) -> None:
        """If starting right at Hoan Kiem Lake, any Hoan Kiem Lake stop must be visited
        BEFORE moving outward to Opera House / Ba Dinh (never leave Hoan Kiem and loop back).
        """
        from ml.optimizer import haversine_km

        pois_path = ROOT_DIR / "data" / "processed" / "hanoi_pois.json"
        with pois_path.open("r", encoding="utf-8") as f:
            pois = json.load(f)

        by_id = {p["id"]: p for p in pois}
        # Deliberately feed candidates in reverse distance order (Opera House first, Hoan Kiem second)
        candidates = [
            {"poi": by_id["curated_006"], "cosine_similarity": 0.72, "match_percent": 90.0, "reasons": []},  # Nhà hát Lớn (0.98 km)
            {"poi": by_id["curated_007"], "cosine_similarity": 0.72, "match_percent": 90.0, "reasons": []},  # Phố đi bộ Hồ Gươm (0.28 km)
            {"poi": by_id["curated_005"], "cosine_similarity": 0.71, "match_percent": 89.0, "reasons": []},  # Múa rối Thăng Long (0.15 km)
        ]
        start_lat, start_lon = 21.0313, 105.8520
        res = optimize_itinerary(
            ranked_candidates=candidates,
            all_pois=pois,
            start_hour=18.0,
            end_hour=23.0,
            budget_vnd=800000,
            max_stops=3,
            start_lat=start_lat,
            start_lon=start_lon,
        )
        stops = res["optimized"]["stops"]
        self.assertEqual(len(stops), 3)
        dists = [
            haversine_km(start_lat, start_lon, s["poi"]["lat"], s["poi"]["lon"]) for s in stops
        ]
        # The stop farthest from Hoan Kiem (Opera House ~0.98km) must come AFTER the stops right at Hoan Kiem!
        self.assertLess(dists[0], dists[-1])
        self.assertEqual(stops[-1]["poi"]["id"], "curated_006")


    def test_random_scenarios_never_violate_constraints(self) -> None:
        rng = random.Random(7)
        pois = backend_main.storage.list_all()
        for _ in range(60):
            start = rng.choice([8.0, 14.0, 17.5, 19.5, 21.0, 22.5, 24.0, 28.0])
            end = rng.choice([h for h in (9.0, 18.0, 21.5, 23.5, 24.5, 26.0, 29.0) if h > start])
            req = {
                "start_hour": start,
                "end_hour": end,
                "budget_vnd": rng.choice([50000, 150000, 550000, 1500000]),
                "max_stops": rng.randint(1, 6),
                "weather": rng.choice(["clear", "rainy"]),
                "transport_mode": rng.choice(["walk", "motorbike", "car"]),
                "preferred_categories": rng.sample(["night_food", "culture_art", "scenic_view"], 2),
            }
            body = _asgi_request("POST", "/api/optimize-itinerary", json=req).json()
            with self.subTest(request=req):
                optimized, baseline = body["optimized"], body["baseline"]
                self.assertLessEqual(len(optimized["stops"]), req["max_stops"])
                self.assertLessEqual(len(baseline["stops"]), len(optimized["stops"]))
                for plan in (optimized, baseline):
                    stops = plan["stops"]
                    self.assertLessEqual(plan["summary"]["total_cost_vnd"], req["budget_vnd"])
                    self.assertEqual(
                        plan["summary"]["night_economy_stops"], sum(s["departure_hour"] > 18 for s in stops)
                    )
                    for s in stops:
                        close = effective_open_window(s["poi"], start, end)[1]
                        self.assertLessEqual(s["departure_hour"], min(close, end) + 0.006)  # rounded to 0.01
                        self.assertLessEqual(abs(s["cosine_similarity"]), 1.0)
                if not optimized["stops"]:
                    entry = {"cosine_similarity": 0.0, "match_percent": 0.0}
                    feasible = [
                        p["id"]
                        for p in pois
                        if p.get("suggest") is not False
                        and simulate_sequence(
                            [{"poi": p, **entry}], 21.0313, 105.8520, start, end, req["budget_vnd"],
                            req["transport_mode"],
                        )
                    ]
                    self.assertEqual(feasible, [], "empty itinerary although venues are feasible")

    def test_single_category_request_is_not_padded_with_other_kinds(self) -> None:
        req = {
            "query_text": "ăn đêm",
            "preferred_categories": ["night_food"],
            "start_hour": 19.0,
            "end_hour": 24.5,
            "budget_vnd": 500000,
            "max_stops": 4,
        }
        stops = _asgi_request("POST", "/api/optimize-itinerary", json=req).json()["optimized"]["stops"]
        self.assertGreater(len(stops), 2)
        self.assertEqual({s["poi"]["category"] for s in stops}, {"night_food"})

    def test_without_chosen_categories_the_written_wish_decides(self) -> None:
        req = {"query_text": "ăn phở rồi xem múa rối", "start_hour": 18.5, "end_hour": 24.5, "max_stops": 3}
        stops = _asgi_request("POST", "/api/optimize-itinerary", json=req).json()["optimized"]["stops"]
        self.assertEqual({s["poi"]["category"] for s in stops}, {"night_food", "culture_art"})
        self.assertTrue(any("Múa rối" in s["poi"]["name"] for s in stops))

    def test_format_hour_rounds_into_next_day(self) -> None:
        self.assertEqual(format_hour(23.999), "00:00 (+1)")
        self.assertEqual(format_hour(18.999), "19:00")
        self.assertEqual(format_hour(26.5), "02:30 (+1)")


class TestFastAPIEndpoints(unittest.TestCase):
    def test_health_and_frontend(self) -> None:
        r_health = _asgi_request("GET", "/api/health")
        self.assertEqual(r_health.status_code, 200)
        body = r_health.json()
        self.assertEqual(body["status"], "ok")
        self.assertGreaterEqual(body["total_pois"], 40)

        r_home = _asgi_request("GET", "/")
        self.assertEqual(r_home.status_code, 200)
        self.assertIn("Hanoi", r_home.text)

    def test_recommend_and_optimize_endpoints(self) -> None:
        r_rec = _asgi_request(
            "POST",
            "/api/recommend",
            json={
                "query_text": "tour đêm di tích lịch sử và phở đêm phố cổ",
                "start_hour": 18.5,
                "end_hour": 23.0,
                "budget_vnd": 500000,
                "top_k": 5,
                "enforce_open_window": True,
            },
        )
        self.assertEqual(r_rec.status_code, 200)
        recs = r_rec.json()["recommendations"]
        self.assertEqual(len(recs), 5)

        r_opt = _asgi_request(
            "POST",
            "/api/optimize-itinerary",
            json={
                "query_text": "ẩm thực đêm Hoàn Kiếm và phố đi bộ",
                "start_hour": 18.0,
                "end_hour": 23.0,
                "budget_vnd": 450000,
                "max_stops": 4,
                "transport_mode": "walk",
            },
        )
        self.assertEqual(r_opt.status_code, 200)
        opt_body = r_opt.json()
        self.assertIn("optimized", opt_body)
        self.assertIn("baseline", opt_body)
        self.assertIn("comparison", opt_body)
        self.assertGreaterEqual(opt_body["optimized"]["summary"]["stop_count"], 2)

    def test_bilingual_chat_and_metrics(self) -> None:
        r_vi = _asgi_request("POST", "/api/chat", json={"message": "Tối nay ăn đêm ở đâu ngon tại Hoàn Kiếm?"})
        self.assertEqual(r_vi.status_code, 200)
        self.assertEqual(r_vi.json()["language"], "vi")

        # Strict midnight + 50k food scenario reported by user
        r_midnight = _asgi_request(
            "POST",
            "/api/chat",
            json={"message": "sau 0h đêm sau 0h đêm thì đi ăn gì với tài chính 50k"},
        )
        self.assertEqual(r_midnight.status_code, 200)
        m_body = r_midnight.json()
        self.assertEqual(m_body["parsed_context"]["start_hour"], 24.0)
        self.assertEqual(m_body["parsed_context"]["strict_max_cost_vnd"], 50000)
        self.assertIn("00:00–03:30", m_body["reply"])
        self.assertGreaterEqual(len(m_body["retrieved_pois"]), 2)
        for item in m_body["retrieved_pois"]:
            p = item["poi"]
            self.assertEqual(p["category"], "night_food", f"Non-food POI leaked: {p['name']}")
            self.assertLessEqual(p["avg_cost_vnd"], 50000, f"Over-budget POI leaked: {p['name']}")

        r_en = _asgi_request("POST", "/api/chat", json={"message": "Best night street food and jazz in Hanoi"})
        self.assertEqual(r_en.status_code, 200)
        self.assertEqual(r_en.json()["language"], "en")

        r_metrics = _asgi_request("GET", "/api/metrics")
        self.assertEqual(r_metrics.status_code, 200)
        self.assertIn("model_evaluation", r_metrics.json())

    def test_selected_district_is_respected(self) -> None:
        for district in ("Cầu Giấy", "Tây Hồ", "Hoàn Kiếm"):
            with self.subTest(district=district):
                r_opt = _asgi_request(
                    "POST", "/api/optimize-itinerary", json={"preferred_district": district}
                )
                self.assertEqual(r_opt.status_code, 200)
                body = r_opt.json()
                stops = body["optimized"]["stops"]
                self.assertFalse(body["district_relaxed"])
                self.assertGreaterEqual(len(stops), 2)
                self.assertEqual({s["poi"]["district"] for s in stops}, {district})

                # The retrained model itself must also favour the district (Cầu Giấy used to get 0/8)
                r_rec = _asgi_request(
                    "POST", "/api/recommend", json={"preferred_district": district, "top_k": 8}
                )
                recs = r_rec.json()["recommendations"]
                self.assertGreaterEqual(sum(x["poi"]["district"] == district for x in recs), 5)

    def test_wards_replace_former_districts(self) -> None:
        pois = _asgi_request("GET", "/api/pois?limit=500").json()["items"]
        for p in pois:
            with self.subTest(p["name"]):
                self.assertEqual(p["ward"], find_ward(p["lat"], p["lon"])["name"])
                self.assertTrue(p["address"].endswith(f"{p['ward']}, Hà Nội"), p["address"])
                self.assertNotIn("quận", (p["address"] + p["description_vi"]).lower())
        only = _asgi_request("GET", f"/api/pois?limit=500&district={quote('Phường Cửa Nam')}").json()["items"]
        self.assertEqual({p["ward"] for p in only}, {"Phường Cửa Nam"})
        former = _asgi_request("GET", f"/api/pois?limit=500&q={quote('quận Đống Đa')}").json()
        self.assertGreater(former["total"], 5)
        r = _asgi_request("POST", "/api/optimize-itinerary", json={"preferred_district": "Phường Cửa Nam"})
        self.assertFalse(r.json()["district_relaxed"])
        self.assertEqual({s["poi"]["ward"] for s in r.json()["optimized"]["stops"]}, {"Phường Cửa Nam"})
        for text, area in (
            ("ăn tối ở phường Hoàn Kiếm", "Phường Hoàn Kiếm"),
            ("ăn tối ở quận Hoàn Kiếm", "Hoàn Kiếm"),
            ("ca phe o nghia do", "Phường Nghĩa Đô"),
            ("cà phê gần chùa Láng", "all"),
            ("dinner in Cua Nam ward", "Phường Cửa Nam"),
        ):
            self.assertEqual(parse_context_from_message(text)["preferred_district"], area, text)

    def test_unknown_district_falls_back_and_says_so(self) -> None:
        r = _asgi_request("POST", "/api/optimize-itinerary", json={"preferred_district": "Sóc Sơn"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["district_relaxed"])
        self.assertTrue(r.json()["optimized"]["stops"])


    def test_search_ignores_accents(self) -> None:
        accented = _asgi_request("GET", "/api/pois", params={"q": "hồ gươm"}).json()
        plain = _asgi_request("GET", "/api/pois", params={"q": "ho guom"}).json()
        self.assertGreater(accented["total"], 0)
        self.assertEqual({p["id"] for p in accented["items"]}, {p["id"] for p in plain["items"]})
        # An accented query stays exact: "phở" must not return every "phố"
        for p in _asgi_request("GET", "/api/pois", params={"q": "phở"}).json()["items"]:
            text = unicodedata.normalize("NFC", json.dumps(p, ensure_ascii=False)).lower()
            self.assertIn("phở", text)


class TestChatAnswers(unittest.TestCase):
    def _chat(self, message: str) -> dict:
        r = _asgi_request("POST", "/api/chat", json={"message": message})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_every_relaxed_constraint_is_reported(self) -> None:
        for message in (
            "sau 0h đi ăn gì 50k",
            "đi đền chùa lúc 4h sáng",
            "ăn tối 5k",
            "ăn đêm ở đống đa 1h sáng",
            "ngắm cảnh ở ba đình 20h đến 22h",
            "cheap beer after 11pm in tay ho",
        ):
            with self.subTest(message=message):
                body = self._chat(message)
                ctx, relaxed = body["parsed_context"], set(body["relaxed_constraints"])
                self.assertTrue(body["retrieved_pois"])
                for item in body["retrieved_pois"]:
                    p = item["poi"]
                    overlap = poi_open_overlap(
                        ctx["start_hour"], ctx["end_hour"], p["open_hour"], p["close_hour"]
                    )
                    if overlap < 0.45:
                        self.assertIn("time", relaxed)
                    if ctx["preferred_district"] not in ("all", p["district"]):
                        self.assertIn("district", relaxed)
                    cap = ctx["strict_max_cost_vnd"]
                    if cap is not None and p["avg_cost_vnd"] > cap:
                        self.assertTrue(relaxed & {"cost", "cost_slightly"})
                self.assertEqual("⚠️" in body["reply"], bool(relaxed))

    def test_closed_venues_are_marked(self) -> None:
        self.assertIn("đóng cửa trong khung giờ", self._chat("đi đền chùa lúc 4h sáng")["reply"])

    def test_kind_of_place_is_respected(self) -> None:
        for message, words in {
            "đi chùa lúc 9h sáng": ("chùa", "đền"),
            "bảo tàng mở 9h sáng": ("bảo tàng",),
            "nhà thờ đẹp": ("nhà thờ",),
            "thủy cung cho bé": ("aquarium",),
            "rạp phim gần Cầu Giấy": ("cinema", "bhd"),
        }.items():
            with self.subTest(message=message):
                names = [r["poi"]["name"].lower() for r in self._chat(message)["retrieved_pois"]]
                self.assertTrue(names)
                for name in names:
                    self.assertTrue(any(w in name for w in words), name)

    def test_where_to_eat_returns_places_to_eat(self) -> None:
        for message in ("Tối nay ăn ở đâu ngon quanh Hoàn Kiếm?", "chỗ ăn ngon gần Hồ Tây", "nhà hàng hải sản tối nay"):
            with self.subTest(message=message):
                found = self._chat(message)["retrieved_pois"]
                self.assertEqual({r["poi"]["category"] for r in found}, {"night_food"})

    def test_planner_wish_names_kinds_of_places(self) -> None:
        for text, expected in {
            "xem kịch rồi đi ăn tối": {"culture_art", "night_food"},
            "xem phim rồi uống cà phê": {"culture_art", "nightlife_cafe"},
            "dạo công viên": {"scenic_view"},
        }.items():
            with self.subTest(text=text):
                self.assertEqual(set(categories_from_text(text)), expected)

    def test_outer_areas_and_area_names_inside_place_names(self) -> None:
        for message, area in {
            "ăn gì ở Hà Đông": "Hà Đông",
            "quán ăn ở Long Biên": "Long Biên",
            "lẩu ở Mỹ Đình": "Từ Liêm",
            "cà phê ở Hai Bà Trưng buổi tối": "Hai Bà Trưng",  # not "Đền Hai Bà Trưng"
        }.items():
            with self.subTest(message=message):
                pois = [r["poi"] for r in self._chat(message)["retrieved_pois"]]
                self.assertEqual({p["district"] for p in pois}, {area})
                self.assertLessEqual({p["category"] for p in pois}, {"night_food", "nightlife_cafe"})
        self.assertEqual(self._chat("đi dạo cầu Long Biên")["parsed_context"]["preferred_district"], "all")

    def test_named_place_comes_first(self) -> None:
        for message, expected in {
            "có gì ở hỏa lò tối nay": "curated_001",
            "hoả lò mấy giờ mở cửa": "curated_001",
            "giờ mở cửa hoàng thành thăng long": "curated_002",
            "ta hien beer": "curated_008",
        }.items():
            with self.subTest(message=message):
                self.assertEqual(self._chat(message)["retrieved_pois"][0]["poi"]["id"], expected)

    def test_new_place_is_found_by_keyword(self) -> None:
        poi = {
            **backend_main.storage.get("curated_041"),
            "id": "custom_test", "name": "Quán Takoyaki Osaka", "name_en": "Takoyaki Osaka", "tags": ["takoyaki"],
        }
        backend_main.recommender.encode_single_poi(poi)
        self.addCleanup(backend_main.recommender.remove_poi, "custom_test")
        ctx = parse_context_from_message("ăn takoyaki tối nay")
        ranked = backend_main.recommender.recommend(ctx=ctx, pois=[*backend_main.storage.list_all(), poi], top_k=1)
        self.assertEqual(ranked[0]["poi"]["id"], "custom_test")

    def test_blank_message_is_rejected(self) -> None:
        self.assertEqual(_asgi_request("POST", "/api/chat", json={"message": "   "}).status_code, 422)

    def test_small_talk_and_unrelated_questions_get_no_places(self) -> None:
        for message in (
            "xin chào", "Cảm ơn bạn nhiều nhé!", "hello", "bạn giúp được gì?", "giá vàng hôm nay bao nhiêu",
            "thời tiết Hà Nội hôm nay thế nào", "asdfgh",
        ):
            with self.subTest(message=message):
                body = self._chat(message)
                self.assertEqual((body["mode"], body["retrieved_pois"]), ("small_talk", []))
        greeted = self._chat("chào bạn, tối nay ăn phở ở đâu")
        self.assertEqual({i["poi"]["category"] for i in greeted["retrieved_pois"]}, {"night_food"})

    def test_real_questions_are_never_taken_for_small_talk(self) -> None:
        path = ROOT_DIR / "data" / "eval" / "independent_queries.json"
        queries = json.loads(path.read_text(encoding="utf-8"))
        for item in queries["dev"] + queries["test"]:
            with self.subTest(question=item["query"]):
                self.assertNotEqual(self._chat(item["query"])["mode"], "small_talk")

    def _talk(self, *messages: str) -> list:
        history, answers = [], []
        for message in messages:
            r = _asgi_request("POST", "/api/chat", json={"message": message, "history": history})
            self.assertEqual(r.status_code, 200)
            body = r.json()
            answers.append(body)
            ids = [i["poi"]["id"] for i in body["retrieved_pois"]]
            history += [
                {"role": "user", "content": message},
                {"role": "assistant", "content": body["reply"], "poi_ids": ids},
            ]
        return answers

    def test_follow_up_keeps_the_conversation(self) -> None:
        first, cheaper, moved, new_topic = self._talk(
            "quán cà phê ở Ba Đình lúc 20h đến 22h", "còn chỗ nào rẻ hơn không?", "thế ở Đống Đa thì sao?",
            "xem múa rối ở đâu",
        )
        for body, district in ((cheaper, "Ba Đình"), (moved, "Đống Đa")):
            ctx = body["parsed_context"]
            self.assertEqual((ctx["start_hour"], ctx["end_hour"]), (20.0, 22.0))
            self.assertEqual((ctx["preferred_categories"], ctx["preferred_district"]), (["nightlife_cafe"], district))
        cheapest = min(i["poi"]["avg_cost_vnd"] for i in first["retrieved_pois"])
        self.assertLess(cheaper["parsed_context"]["strict_max_cost_vnd"], cheapest)
        seen = {i["poi"]["id"] for i in first["retrieved_pois"]}
        self.assertFalse(seen & {i["poi"]["id"] for i in cheaper["retrieved_pois"]})
        self.assertEqual(new_topic["parsed_context"]["preferred_district"], "all")
        self.assertEqual(new_topic["retrieved_pois"][0]["poi"]["id"], "curated_005")

    def test_minor_sights_only_appear_when_named(self) -> None:
        minor = {p["id"] for p in backend_main.storage.list_all() if p.get("suggest") is False}
        self.assertGreater(len(minor), 20)
        for message in ("free things to see tonight", "đi di tích buổi tối", "tối nay nên đi đâu"):
            shown = {i["poi"]["id"] for i in self._chat(message)["retrieved_pois"]}
            self.assertFalse(shown & minor, message)
        self.assertEqual(self._chat("khỉ vàng ở đâu")["retrieved_pois"][0]["poi"]["name"], "Khỉ vàng")
        body = _asgi_request("POST", "/api/optimize-itinerary", json={"budget_vnd": 50000}).json()
        stops = body["optimized"]["stops"] + body["baseline"]["stops"]
        self.assertFalse({s["poi"]["id"] for s in stops} & minor)


class TestClaudeAnswers(unittest.TestCase):
    """The SDK client is replaced, so nothing is sent or billed."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "secret-key"})
        env.start()
        self.addCleanup(env.stop)
        patcher = mock.patch.object(claude_writer.anthropic, "Anthropic")
        self.client = patcher.start()
        self.addCleanup(patcher.stop)
        self.create = self.client.return_value.__enter__.return_value.beta.messages.create
        claude_writer._usage.update(day="", count=0)

    @staticmethod
    def _response(stop_reason: str = "end_turn") -> SimpleNamespace:
        blocks = [
            SimpleNamespace(type="thinking", thinking="nghĩ"),
            SimpleNamespace(type="text", text="Bạn thử "),
            SimpleNamespace(type="text", text="**Phở**"),
        ]
        return SimpleNamespace(stop_reason=stop_reason, content=blocks)

    def _chat(self, message: str = "ăn đêm", **extra) -> dict:
        return _asgi_request("POST", "/api/chat", json={"message": message, **extra}).json()

    def test_answer_comes_from_claude_and_the_listed_places(self) -> None:
        self.create.return_value = self._response()
        history = [{"role": "assistant", "content": "Chào bạn"}, {"role": "user", "content": "xin chào"}]
        body = self._chat(history=history)
        self.assertEqual((body["mode"], body["reply"]), ("contrastive_rag_claude", "Bạn thử **Phở**"))
        self.assertTrue(body["retrieved_pois"])
        sent = self.create.call_args.kwargs
        self.assertEqual((sent["model"], sent["fallbacks"]), ("claude-opus-5-6", "default"))
        self.assertEqual(sent["messages"][0]["role"], "user")
        for item in body["retrieved_pois"]:
            self.assertIn(item["poi"]["name"], sent["messages"][-1]["content"])

    def test_problems_fall_back_to_the_local_answer(self) -> None:
        request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        errors = claude_writer.anthropic
        unauthorized = errors.AuthenticationError(
            "invalid x-api-key", response=httpx.Response(401, request=request), body=None
        )
        for problem in (unauthorized, errors.APITimeoutError(request=request), self._response("refusal"),
                        self._response("max_tokens")):
            with self.subTest(problem=type(problem).__name__), self.assertLogs("ml.claude_writer", "WARNING") as logs:
                self.create.side_effect = [problem]
                body = self._chat()
                self.assertEqual(body["mode"], "contrastive_rag_local")
                self.assertTrue(body["retrieved_pois"])
                self.assertNotIn("secret-key", "".join(logs.output))

    def test_daily_limit_and_small_talk_avoid_paid_calls(self) -> None:
        self.create.return_value = self._response()
        self._chat("xin chào")
        self.create.assert_not_called()
        with mock.patch.dict(os.environ, {"CLAUDE_DAILY_LIMIT": "1"}):
            self.assertEqual(self._chat()["mode"], "contrastive_rag_claude")
            with self.assertLogs("ml.claude_writer", "WARNING"):
                self.assertEqual(self._chat()["mode"], "contrastive_rag_local")
        self.assertEqual(self.create.call_count, 1)


class TestAdminEndpoints(unittest.TestCase):
    """Runs against a temporary copy so the real dataset is never written to."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        storage = backend_main.storage
        original_path = storage.path
        self.addCleanup(self._restore_storage, original_path)
        storage.path = Path(tmp.name) / "pois.json"
        storage.path.write_bytes(original_path.read_bytes())
        storage.reload()

        env = mock.patch.dict(os.environ, {"ADMIN_API_KEY": ADMIN_KEY})
        env.start()
        self.addCleanup(env.stop)

        reports = mock.patch.multiple(
            backend_main,
            reports=backend_reports.ReportStorage(Path(tmp.name) / "reports.json"),
            report_limit=RateLimit(per_visitor=3, total=5, seconds=600),
        )
        reports.start()
        self.addCleanup(reports.stop)

    @staticmethod
    def _restore_storage(path: Path) -> None:
        backend_main.storage.path = path
        backend_main.storage.reload()
        backend_main.recommender.refresh_poi_embeddings(backend_main.storage.list_all())

    def test_visitor_reports_reach_only_the_admin(self) -> None:
        def report(visitor: str = "1.1.1.1", **body) -> int:
            body = {"poi_id": "curated_001", "kind": "hours", "note": " nghỉ thứ Hai ", **body}
            return _asgi_request("POST", "/api/reports", json=body, headers={"CF-Connecting-IP": visitor}).status_code

        for bad, status in (({"poi_id": "nope"}, 404), ({"kind": "spam"}, 422), ({"note": "x" * 301}, 422)):
            with self.subTest(bad=bad):
                self.assertEqual(report(**bad), status)
        before = backend_main.storage.get("curated_001")
        with mock.patch.dict(os.environ, {"RENDER": "true"}):  # only there the header tells who is asking
            self.assertEqual([report() for _ in range(4)], [201, 201, 201, 429])
            self.assertEqual(report("2.2.2.2", kind="closed", note=""), 201)
        self.assertEqual(backend_main.storage.get("curated_001"), before)

        for method, url in (("GET", "/api/reports"), ("DELETE", "/api/reports/1")):
            self.assertEqual(_asgi_request(method, url).status_code, 401)
        items = _asgi_request("GET", "/api/reports", headers=ADMIN_HEADERS).json()["items"]
        self.assertEqual([(r["kind"], r["note"]) for r in items], [("closed", "")] + [("hours", "nghỉ thứ Hai")] * 3)
        self.assertEqual(items[0]["poi"]["id"], "curated_001")
        self.assertNotIn("1.1.1.1", json.dumps(items))

        url = f"/api/reports/{items[0]['id']}"
        self.assertEqual(_asgi_request("DELETE", url, headers=ADMIN_HEADERS).status_code, 200)
        self.assertEqual(_asgi_request("DELETE", url, headers=ADMIN_HEADERS).status_code, 404)
        _asgi_request("DELETE", "/api/pois/curated_001", headers=ADMIN_HEADERS)
        items = _asgi_request("GET", "/api/reports", headers=ADMIN_HEADERS).json()["items"]
        self.assertEqual([r["poi"] for r in items], [None] * 3)

    def test_admin_can_change_the_opening_days(self) -> None:
        url = "/api/pois/curated_001"
        change = {"open_hour": 18.0, "close_hour": 24.0, "weekly_hours": "Tu,We 18:00-24:00"}
        self.assertEqual(_asgi_request("PUT", url, json=change, headers=ADMIN_HEADERS).status_code, 200)
        week = _asgi_request("GET", url).json()["week"]
        self.assertEqual([bool(day) for day in week], [False, True, True, False, False, False, False])
        # New hours alone keep the days
        _asgi_request("PUT", url, json={"open_hour": 17.0}, headers=ADMIN_HEADERS)
        week = _asgi_request("GET", url).json()["week"]
        self.assertEqual((week[0], week[1]), ([], [[17.0, 24.0]]))
        self.assertEqual(_asgi_request("PUT", url, json={"weekly_hours": "lúc nào cũng mở"}, headers=ADMIN_HEADERS).status_code, 422)
        _asgi_request("PUT", url, json={"weekly_hours": ""}, headers=ADMIN_HEADERS)
        self.assertIsNone(_asgi_request("GET", url).json()["week"])

    def test_admin_poi_crud_and_cold_start_embedding(self) -> None:
        # Create a brand-new Night Economy event -> encoded on-the-fly by Contrastive Tower
        r_create = _asgi_request(
            "POST",
            "/api/pois",
            headers=ADMIN_HEADERS,
            json={
                "name": "Lễ hội Ánh sáng Đêm Hồ Gươm (Test)",
                "name_en": "Hoan Kiem Night Light Festival (Test)",
                "category": "heritage_night",
                "district": "Hoàn Kiếm",
                "lat": 21.0291,
                "lon": 105.8525,
                "open_hour": 19.0,
                "close_hour": 23.0,
                "is_night_economy": True,
                "avg_cost_vnd": 50000,
                "duration_min": 60,
                "description_vi": "Sự kiện trình chiếu ánh sáng nghệ thuật ban đêm tại Hồ Gươm.",
            },
        )
        self.assertEqual(r_create.status_code, 201)
        self.assertEqual(r_create.json()["poi"]["address"], "Phường Hoàn Kiếm, Hà Nội")
        new_id = r_create.json()["poi"]["id"]

        # Retrieve & update
        r_get = _asgi_request("GET", f"/api/pois/{new_id}")
        self.assertEqual(r_get.status_code, 200)

        r_upd = _asgi_request("PUT", f"/api/pois/{new_id}", json={"avg_cost_vnd": 80000}, headers=ADMIN_HEADERS)
        self.assertEqual(r_upd.status_code, 200)
        self.assertEqual(r_upd.json()["poi"]["avg_cost_vnd"], 80000)
        moved = _asgi_request(
            "PUT", f"/api/pois/{new_id}", json={"lat": 21.0245, "lon": 105.8415}, headers=ADMIN_HEADERS
        ).json()["poi"]
        self.assertEqual((moved["ward"], moved["address"]), ("Phường Cửa Nam", "Phường Cửa Nam, Hà Nội"))

        # Clean up test POI
        r_del = _asgi_request("DELETE", f"/api/pois/{new_id}", headers=ADMIN_HEADERS)
        self.assertEqual(r_del.status_code, 200)

    def test_writes_require_admin_key(self) -> None:
        new_poi = {"name": "Không được phép", "lat": 21.03, "lon": 105.85}
        calls = [
            ("POST", "/api/pois", {"json": new_poi}),
            ("PUT", "/api/pois/curated_001", {"json": {"rating": 1.0}}),
            ("DELETE", "/api/pois/curated_001", {}),
        ]
        before = backend_main.storage.list_all()
        for method, url, kwargs in calls:
            with self.subTest(method=method):
                self.assertEqual(_asgi_request(method, url, **kwargs).status_code, 401)
                wrong = _asgi_request(method, url, headers={"X-Admin-Key": "wrong"}, **kwargs)
                self.assertEqual(wrong.status_code, 401)
                with mock.patch.dict(os.environ, {"ADMIN_API_KEY": ""}):
                    unset = _asgi_request(method, url, headers={"X-Admin-Key": ""}, **kwargs)
                self.assertEqual(unset.status_code, 503)
        self.assertEqual(backend_main.storage.list_all(), before)

    def test_cross_origin_requests_are_not_allowed_by_default(self) -> None:
        r = _asgi_request("GET", "/api/health", headers={"Origin": "https://evil.example"})
        self.assertNotIn("access-control-allow-origin", r.headers)

    def test_update_rejects_invalid_hours(self) -> None:
        url = "/api/pois/curated_001"  # open 19:00 - 21:00
        for bad in ({"close_hour": 5.0}, {"open_hour": 22.0}, {"open_hour": 20.0, "close_hour": 20.0}):
            with self.subTest(update=bad):
                self.assertEqual(_asgi_request("PUT", url, json=bad, headers=ADMIN_HEADERS).status_code, 400)
        r_ok = _asgi_request("PUT", url, json={"close_hour": 26.0}, headers=ADMIN_HEADERS)
        self.assertEqual(r_ok.status_code, 200)
        r_missing = _asgi_request("PUT", "/api/pois/nope", json={"rating": 4.0}, headers=ADMIN_HEADERS)
        self.assertEqual(r_missing.status_code, 404)

    def test_failed_write_changes_nothing(self) -> None:
        before = backend_main.storage.list_all()
        calls = [
            ("POST", "/api/pois", {"name": "Quán ma", "lat": 21.03, "lon": 105.85}),
            ("PUT", "/api/pois/curated_001", {"rating": 1.0}),
            ("DELETE", "/api/pois/curated_001", None),
        ]
        with mock.patch.object(Path, "replace", side_effect=PermissionError("read-only")):
            for method, url, body in calls:
                with self.subTest(method=method), self.assertLogs("backend.main", "ERROR"):
                    r = _asgi_request(method, url, json=body, headers=ADMIN_HEADERS)
                    self.assertEqual(r.status_code, 500)
                    self.assertIsInstance(r.json()["detail"], str)
        self.assertEqual(backend_main.storage.list_all(), before)

    def test_create_rejects_unusable_pois(self) -> None:
        base = {"name": "Quán thử", "lat": 21.03, "lon": 105.85}
        for bad, status in (
            ({"name": "   "}, 422),
            ({"lat": 21.12, "lon": 105.96}, 422),  # Từ Sơn, Bắc Ninh
            ({"open_hour": 18, "close_hour": 19, "duration_min": 240}, 400),
        ):
            with self.subTest(update=bad):
                r = _asgi_request("POST", "/api/pois", json={**base, **bad}, headers=ADMIN_HEADERS)
                self.assertEqual(r.status_code, status)

    def test_restart_does_not_bring_back_stale_embeddings(self) -> None:
        edited = {"name": "Phở đêm ABC", "category": "night_food", "avg_cost_vnd": 30000}
        r = _asgi_request("PUT", "/api/pois/curated_001", json=edited, headers=ADMIN_HEADERS)
        self.assertEqual(r.status_code, 200)
        live = backend_main.recommender._poi_embeddings["curated_001"]

        # The vector saved at training time no longer matches the edited POI...
        saved = backend_main.ContrastiveRecommender()._poi_embeddings["curated_001"]
        self.assertLess(float(live @ saved), 0.99)

        # ...so a fresh server start on the same data file must not use it
        with mock.patch.object(POIStorage.__init__, "__defaults__", (backend_main.storage.path,)):
            restarted = runpy.run_path(backend_main.__file__)
        np.testing.assert_allclose(
            restarted["recommender"]._poi_embeddings["curated_001"], live, atol=1e-4
        )


class TestCrawlerSafety(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.json_path = self.dir / "hanoi_pois.json"
        self.admin_poi = {**crawler.CURATED_HANOI_POIS[0], "id": "custom_1", "source": "admin_created"}
        self.old = [self.admin_poi, {**crawler.CURATED_HANOI_POIS[1], "id": "osm_old", "source": "osm"}]
        self.json_path.write_text(json.dumps(self.old, ensure_ascii=False), encoding="utf-8")
        for name, value in {
            "OUTPUT_DIR": self.dir,
            "JSON_PATH": self.json_path,
            "CSV_PATH": self.dir / "hanoi_pois.csv",
            "REPORT_PATH": self.dir / "crawl_report.json",
            "fetch_wikipedia_summary": lambda *_a, **_k: None,
        }.items():
            patcher = mock.patch.object(crawler, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        sleep = mock.patch.object(crawler.time, "sleep")
        sleep.start()
        self.addCleanup(sleep.stop)

    def _crawl(self, osm_elements: list) -> None:
        with mock.patch.object(crawler, "query_overpass_hanoi", return_value=osm_elements):
            with contextlib.redirect_stdout(io.StringIO()):
                crawler.run_crawl()

    def test_overpass_failure_keeps_dataset(self) -> None:
        before = self.json_path.read_bytes()
        with self.assertRaises(RuntimeError):
            self._crawl([])
        self.assertEqual(self.json_path.read_bytes(), before)

    NEW_BAR = {
        "type": "node", "id": 7, "lat": 21.03, "lon": 105.84,
        "tags": {"name": "Quán Mới", "amenity": "bar", "opening_hours": "17:00-24:00", "addr:street": "Phố Mới"},
    }

    def _stored_ids(self) -> list:
        return [p["id"] for p in json.loads(self.json_path.read_text(encoding="utf-8"))]

    def test_crawl_only_adds_new_places(self) -> None:
        def variant(osm_id: int, lat: float = 21.05, **tags: str) -> dict:
            return {**self.NEW_BAR, "id": osm_id, "lat": lat, "tags": {**self.NEW_BAR["tags"], **tags}}

        elements = [
            self.NEW_BAR,
            variant(8, name="quan bar MOI"),  # the same name written differently
            variant(9, lat=21.0303, name="Mới Rooftop"),  # 30 m away, name contained
            variant(10, name="Không Rõ Giờ", opening_hours=""),
            variant(11, name="Chuỗi Lớn", brand="Chuỗi Lớn"),
            variant(12, name="Quán Khác"),
        ]
        self._crawl(elements)
        first = self._stored_ids()
        self.assertEqual({i for i in first if i.startswith("osm_n_")}, {"osm_n_7", "osm_n_12"})
        self._crawl(elements)
        self.assertEqual(self._stored_ids(), first)

    def test_successful_crawl_keeps_stored_pois_and_backup(self) -> None:
        self._crawl([self.NEW_BAR])
        ids = self._stored_ids()
        self.assertEqual(ids.count("custom_1"), 1)
        self.assertIn("osm_n_7", ids)
        self.assertIn("osm_old", ids)
        backup = json.loads((self.dir / "hanoi_pois.json.bak").read_text(encoding="utf-8"))
        self.assertEqual(backup, self.old)


class TestOpeningHoursParser(unittest.TestCase):
    def test_osm_formats(self) -> None:
        cases = {
            "08:00-22:00": (8.0, 22.0),
            "17:00-02:00": (17.0, 26.0),
            "24/7": (0.0, 24.0),
            "Mo-Su 12:00-15:00,19:00-22:00": (19.0, 22.0),
            "Mo 11:30-14:00,17:30-23:00; Tu-Su 11:30-14:00,17:30-22:00": (17.5, 22.0),
            "Mo-Sa 07:00-19:00, Su 07:00-17:00": (7.0, 19.0),
            "unknown": (10.0, 23.0),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(crawler.parse_opening_hours(raw, 10.0, 23.0), expected)

    def test_stored_dataset_is_tidied(self) -> None:
        for p in backend_main.storage.list_all():
            if p["source"] == "osm":
                self.assertEqual(crawler.tidy_osm_poi(p), p, p["name"])

    def test_stored_dataset_has_no_repeated_places(self) -> None:
        pois = backend_main.storage.list_all()
        self.assertEqual(len({p["id"] for p in pois}), len(pois))
        ids = {p["id"] for p in pois}
        picks = {f"osm_{ref[0]}_{ref.split('/')[1]}" for ref in crawler.OSM_PICKS}
        self.assertLessEqual(picks, ids)
        self.assertFalse(ids & {f"osm_{ref[0]}_{ref.split('/')[1]}" for ref in crawler.OSM_SKIP})
        for p in pois:
            if p["id"] in picks:
                self.assertFalse(crawler.is_duplicate(p, [q for q in pois if q["id"] != p["id"]]), p["name"])

    def test_stored_dataset_matches_parser(self) -> None:
        for p in backend_main.storage.list_all():
            if p.get("osm_opening_hours"):
                hours = (p["open_hour"], p["close_hour"])
                self.assertEqual(crawler.parse_opening_hours(p["osm_opening_hours"], *hours), hours, p["name"])


class TestQueryParsing(unittest.TestCase):
    DEFAULT_WINDOW = (18.0, 23.0)

    def test_time_window(self) -> None:
        cases = {
            "from 7pm to 11pm street food": (19, 23),
            "from 10pm to 2am bars": (22, 26),
            "from 7 to 11 pm": (19, 23),
            "từ 7 giờ đến 10 giờ tối đi đâu": (19, 22),
            "từ 22h đến 2h": (22, 26),
            "19h30-23h đi đâu": (19.5, 23),
            "7h tối đến nửa đêm": (19, 24),
            "chiều nay từ 2h đến 5h": (14, 17),
            "2 giờ chiều đi đâu chơi": (14, 17.5),
            "after 5pm coffee": (17, 20.5),
            "sau 0h đêm ăn gì": (24, 27.5),
            "1h sáng ăn gì": (25, 28.5),
            "after midnight": (24, 27.5),
            "an gi luc 7h toi": (19, 22.5),
            "trước 22h": (18, 22),
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                ctx = parse_context_from_message(message)
                self.assertEqual((ctx["start_hour"], ctx["end_hour"]), expected)

    def test_now_means_the_current_hanoi_time(self) -> None:
        for hour, expected in ((1, (25.5, 29.0)), (20, (20.5, 24.0)), (5, (29.0, 30.0))):
            moment = dt.datetime(2026, 1, 1, hour, 40, tzinfo=rag_assistant._HANOI_TZ)
            with mock.patch.object(rag_assistant.dt, "datetime") as clock:
                clock.now.return_value = moment
                ctx = parse_context_from_message("quán nào mở cửa bây giờ")
            self.assertEqual((ctx["start_hour"], ctx["end_hour"]), expected)

    def test_numbers_that_are_not_times(self) -> None:
        for message in (
            "nhóm 2-3 người đi ăn tối",
            "quán ăn 10-20k",
            "đi chơi trong 3 giờ buổi tối",
            "đi chơi 2-3 giờ",
            "3 hours tour",
            "đi chơi 2 đêm ở Hà Nội",
            "quán mở cửa 24h",
        ):
            with self.subTest(message=message):
                ctx = parse_context_from_message(message)
                self.assertEqual((ctx["start_hour"], ctx["end_hour"]), self.DEFAULT_WINDOW)

    def test_budget(self) -> None:
        cases = {
            "ngân sách 1 triệu đi ăn tối": 1_000_000,
            "tối nay có 1tr5 đi đâu": 1_500_000,
            "1,5 triệu": 1_500_000,
            "1 triệu rưỡi": 1_500_000,
            "2 triệu 3 người": 2_000_000,
            "1.500.000đ": 1_500_000,
            "50.000 đồng": 50_000,
            "50000đ": 50_000,
            "quán ăn 10-20k": 20_000,
            "miễn phí": 0,
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(parse_context_from_message(message)["budget_vnd"], expected)

    def test_keywords_match_whole_words_and_unaccented_text(self) -> None:
        def cats(message: str) -> list:
            ctx = parse_context_from_message(message)
            return ctx["preferred_categories"] if ctx["strict_categories"] else []

        self.assertEqual(parse_context_from_message("Is train street open?")["weather"], "clear")
        self.assertEqual(parse_context_from_message("rainy night")["weather"], "rainy")
        self.assertEqual(cats("What is the weather like, great places to start?"), [])
        self.assertEqual(cats("Any review of public places"), [])
        self.assertEqual(cats("chào bạn, đến đây chơi"), [])
        self.assertEqual(cats("best bars and cocktails"), ["nightlife_cafe"])
        self.assertEqual(cats("di an gi o ho guom"), ["night_food"])
        self.assertEqual(cats("pho co co gi choi"), [])
        self.assertEqual(
            parse_context_from_message("quan ca phe gan ho tay")["preferred_district"], "Tây Hồ"
        )


class TestOpeningDays(unittest.TestCase):
    MONDAY, FRIDAY, SATURDAY = dt.date(2027, 1, 4), dt.date(2027, 1, 8), dt.date(2027, 1, 9)

    def test_reads_opening_hours_texts(self) -> None:
        def days(raw: str) -> str:
            return "".join("1" if day else "0" for day in parse_week(raw))

        for raw, expected in {
            "24/7": "1111111", "Mo-Su 08:00-22:00": "1111111", "08:00-22:00": "1111111",
            "Tu-Su 08:30-17:30": "0111111", "Fr-Su 18:00-24:00": "0000111", "Sa-Mo 09:00-12:00": "1000011",
            "Mo-Fr 08:00-17:00; Sa,Su off": "1111100", "Mo-Su 08:00-17:00; Mo off": "0111111",
        }.items():
            with self.subTest(raw=raw):
                self.assertEqual(days(raw), expected)
        for raw in ("", "We 00:31:18:31", "by appointment", "sunset-22:00"):
            with self.subTest(raw=raw):
                self.assertIsNone(parse_week(raw))

    def test_hours_of_the_day_replace_the_usual_ones(self) -> None:
        poi = {"open_hour": 8.0, "close_hour": 22.0, "osm_opening_hours": "Mo-Th 08:00-12:00,17:00-21:00; Fr-Sa 20:00-02:00"}
        evening = on_date(poi, self.MONDAY, 17.5, 23.5)
        self.assertEqual((evening["open_hour"], evening["close_hour"]), (17.0, 21.0))
        self.assertEqual(on_date(poi, self.FRIDAY, 20.0, 27.0)["close_hour"], 26.0)
        self.assertTrue(on_date(poi, dt.date(2027, 1, 10), 9.0, 12.0)["closed_day"])
        unknown = {"open_hour": 8.0, "close_hour": 22.0}
        self.assertNotIn("closed_day", on_date(unknown, self.MONDAY, 17.5, 23.5))
        self.assertIsNone(week_of(unknown))
        self.assertIsNone(week_of({**poi, "weekly_hours": ""}))

    def test_an_evening_lasts_until_six(self) -> None:
        hanoi = dt.timezone(dt.timedelta(hours=7))
        self.assertEqual(tour_day(dt.datetime(2027, 1, 9, 1, 30, tzinfo=hanoi)), self.FRIDAY)
        self.assertEqual(tour_day(dt.datetime(2027, 1, 8, 23, 30, tzinfo=dt.timezone.utc)), self.SATURDAY)

    def test_holidays(self) -> None:
        for day, expected in (((2027, 2, 6), "tet"), ((2027, 9, 2), "national_day"), ((2027, 1, 1), "new_year"), ((2027, 3, 10), None)):
            self.assertEqual(holiday_on(dt.date(*day)), expected)

    def test_every_known_week_in_the_data_is_readable(self) -> None:
        for poi in backend_main.storage.list_all():
            if poi.get("weekly_hours"):
                self.assertIsNotNone(week_of(poi), poi["id"])
                self.assertTrue(all(week_of(poi)) or poi.get("hours_source"), poi["id"])

    def test_itinerary_and_suggestions_respect_the_day(self) -> None:
        body = {"query_text": "tour đêm di tích lịch sử", "start_hour": 18, "end_hour": 23.5, "budget_vnd": 1500000}
        for day in (self.MONDAY, self.SATURDAY):
            request = {**body, "date": day.isoformat()}
            plan = _asgi_request("POST", "/api/optimize-itinerary", json=request).json()
            found = _asgi_request("POST", "/api/recommend", json={**request, "top_k": 30}).json()["recommendations"]
            self.assertTrue(plan["optimized"]["stops"])
            for entry in plan["optimized"]["stops"] + found:
                week = entry["poi"]["week"]
                self.assertTrue(week is None or week[day.weekday()], entry["poi"]["name"])
            closed = [p["id"] for p in plan["closed_that_day"]]
            self.assertEqual("curated_001" in closed, day == self.MONDAY)
        self.assertEqual(_asgi_request("POST", "/api/optimize-itinerary", json={**body, "date": "mai"}).status_code, 422)

    def test_assistant_understands_days(self) -> None:
        def ask(text: str, history=()) -> dict:
            return backend_main.assistant.answer(
                message=text, pois=backend_main.storage.list_all(), history=list(history), today=dt.date(2027, 1, 6)
            )

        for text, date in (
            ("tối nay đi đâu", "2027-01-06"), ("ngày mai ăn gì", "2027-01-07"), ("thứ 7 này đi chợ đêm", "2027-01-09"),
            ("tối thứ hai đi tour đêm", "2027-01-11"), ("where to eat on Friday", "2027-01-08"),
        ):
            with self.subTest(text=text):
                self.assertEqual(ask(text)["parsed_context"]["date"], date)
        reply = ask("tour đêm hỏa lò tối nay có không?")
        self.assertEqual(reply["retrieved_pois"][0]["poi"]["id"], "curated_001")
        self.assertIn("đóng cửa ngày bạn hỏi", reply["reply"])
        self.assertIn("closed on the day", ask("Is the ethnology museum open on Monday at 10am?")["reply"])
        self.assertIn("Lăng Chủ tịch", ask("Lăng Bác thứ hai có mở không?")["retrieved_pois"][0]["poi"]["name"])
        # The day is not part of what the visitor looks for
        self.assertNotIn("hai", parse_context_from_message("quán phở mở tối thứ hai")["query_text"])
        self.assertEqual(parse_context_from_message("bảo tàng nào mở sáng thứ hai")["end_hour"], 12.0)


class TestChangingStops(unittest.TestCase):
    BODY = {
        "query_text": "tour đêm di tích, ẩm thực phố cổ và dạo phố đi bộ", "date": "2027-01-06",
        "start_hour": 17.5, "end_hour": 23.5, "budget_vnd": 550000, "max_stops": 4,
    }

    def _plan(self, **changes) -> dict:
        response = _asgi_request("POST", "/api/optimize-itinerary", json={**self.BODY, **changes})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    @staticmethod
    def _ids(plan: dict) -> list:
        return [s["poi"]["id"] for s in plan["optimized"]["stops"]]

    def test_every_option_makes_a_sound_itinerary(self) -> None:
        ids = self._ids(self._plan())
        for replace_id in (ids[1], None):
            body = {**self.BODY, "stop_ids": ids, "replace_id": replace_id}
            options = _asgi_request("POST", "/api/stop-options", json=body).json()["options"]
            self.assertTrue(options)
            for option in options:
                self.assertNotIn(option["poi"]["id"], ids)
                self.assertEqual(set(option["stop_ids"]), {*ids, option["poi"]["id"]} - {replace_id})
                plan = self._plan(stop_ids=option["stop_ids"], keep_order=True)
                self.assertEqual(self._ids(plan), option["stop_ids"])
                self.assertEqual([s["issues"] for s in plan["optimized"]["stops"]], [[]] * len(option["stop_ids"]))
                self.assertLessEqual(plan["optimized"]["summary"]["total_cost_vnd"], self.BODY["budget_vnd"])

    def test_chosen_stops_are_kept_and_problems_named(self) -> None:
        ids = self._ids(self._plan())
        self.assertEqual(self._ids(self._plan(stop_ids=ids[::-1], keep_order=True)), ids[::-1])
        plan = self._plan(stop_ids=["curated_001", *ids, "deleted_place"], budget_vnd=300000)
        self.assertCountEqual(self._ids(plan), ["curated_001", *ids])
        self.assertEqual(plan["missing_ids"], ["deleted_place"])
        issues = {s["poi"]["id"]: s["issues"] for s in plan["optimized"]["stops"]}
        self.assertIn("closed_day", issues["curated_001"])
        self.assertIn("over_budget", sum(issues.values(), []))
        self.assertEqual(self._ids(self._plan(stop_ids=ids[:1])), ids[:1])

    def test_rejects_unusable_stops(self) -> None:
        def status(url: str, **changes) -> int:
            return _asgi_request("POST", url, json={**self.BODY, **changes}).status_code

        self.assertEqual(status("/api/optimize-itinerary", stop_ids=["nope"]), 404)
        self.assertEqual(status("/api/optimize-itinerary", stop_ids=[f"curated_{i:03}" for i in range(1, 10)]), 422)
        self.assertEqual(status("/api/stop-options", stop_ids=["curated_001"], replace_id="curated_002"), 404)


class TestInterfaceTexts(unittest.TestCase):
    """Every fixed text has an English version with the same {values}."""

    def test_translations_are_complete(self) -> None:
        frontend = ROOT_DIR / "frontend"
        source = (frontend / "i18n.js").read_text(encoding="utf-8")
        pairs = re.findall(r'^  ("(?:[^"\\]|\\.)*"): ("(?:[^"\\]|\\.)*"),$', source, re.M)
        english = {json.loads(vi): json.loads(en) for vi, en in pairs}
        self.assertEqual(len(english), len(pairs), "a text is listed twice")
        for vi, en in english.items():
            self.assertEqual(set(re.findall(r"{\w+}", vi)), set(re.findall(r"{\w+}", en)), vi)

        used = set()
        for name in ("app.js", "trip.js"):
            script = (frontend / name).read_text(encoding="utf-8")
            used.update(json.loads(text) for text in re.findall(r'\bt\(("(?:[^"\\]|\\.)*")', script))
        used.update(re.findall(r'reasons\.append\("([^"]+)"\)', (ROOT_DIR / "ml" / "inference.py").read_text(encoding="utf-8")))
        used.update(re.findall(r'detail="([^"]+)"', (ROOT_DIR / "backend" / "main.py").read_text(encoding="utf-8")))
        used.discard("Frontend index.html not found.")
        self.assertGreater(len(used), 150)
        self.assertEqual(sorted(used - set(english)), [])


if __name__ == "__main__":
    unittest.main()
