"""Thread-safe inference engine for Two-Tower Contrastive Learning POI Retrieval.

Supports hot-updating POI embeddings whenever an administrator creates, edits,
or deletes a Hanoi Night Economy destination via the REST API, as well as strict
intent/category, opening-hour, and budget filtering for grounded RAG & planning.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

from data.generate_training_pairs import time_overlap_hours
from data.wards import in_area
from ml.features import FeatureExtractor
from ml.lexical import LexicalIndex
from ml.model import TwoTowerContrastiveNet

ROOT_DIR = Path(__file__).resolve().parent.parent
CHECKPOINT_DIR = ROOT_DIR / "ml" / "checkpoints"

# Weight of keyword matches next to the model's cosine similarity; chosen on the "dev" questions of
# data/eval/independent_queries.json, never on its "test" questions.
LEXICAL_WEIGHT = 2.5
# A cosine of this size already counts as half a full keyword match (long texts dilute it)
LEXICAL_HALF_POINT = 0.1


def poi_open_overlap(start_h: float, end_h: float, open_h: float, close_h: float) -> float:
    """Compute overlap hours between user window [start_h, end_h] and POI [open_h, close_h],
    properly handling 24/7 venues (0.0-24.0) and overnight schedules (e.g. 18.0-27.0 or 22.0-29.0).
    """
    if open_h == 0.0 and close_h >= 24.0:
        return max(0.0, end_h - start_h)
    return time_overlap_hours(start_h, end_h, open_h, close_h)


class ContrastiveRecommender:
    def __init__(self, checkpoint_dir: Path = CHECKPOINT_DIR):
        self.checkpoint_dir = checkpoint_dir
        self._lock = threading.RLock()
        self._indexed_pois: Dict[str, Dict[str, Any]] = {}
        self._lexical_index: Optional[LexicalIndex] = None  # rebuilt on demand after a change
        self.device = torch.device("cpu")
        self.reload_checkpoints()

    def reload_checkpoints(self) -> None:
        with self._lock:
            self.fe: FeatureExtractor = FeatureExtractor.load(self.checkpoint_dir / "feature_extractor.pkl")
            ckpt = torch.load(
                self.checkpoint_dir / "contrastive_model.pt",
                map_location=self.device,
                weights_only=True,
            )
            self.model = TwoTowerContrastiveNet(
                context_dim=ckpt["context_dim"],
                poi_dim=ckpt["poi_dim"],
                hidden_dim=ckpt["hidden_dim"],
                embed_dim=ckpt["embed_dim"],
            ).to(self.device)
            self.model.load_state_dict(ckpt["state_dict"])
            self.model.eval()

            self._poi_embeddings: Dict[str, np.ndarray] = {}
            emb_path = self.checkpoint_dir / "poi_embeddings.npz"
            if emb_path.exists():
                data = np.load(emb_path, allow_pickle=False)
                for pid, vec in zip(data["poi_ids"].tolist(), data["embeddings"]):
                    self._poi_embeddings[str(pid)] = vec.astype(np.float32)

    def refresh_poi_embeddings(self, pois: List[Dict[str, Any]]) -> None:
        """Re-encode all POIs into the shared Contrastive Embedding Space."""
        if not pois:
            return
        with self._lock:
            poi_feats = self.fe.transform_pois(pois)
            with torch.no_grad():
                vecs = self.model.encode_poi(torch.from_numpy(poi_feats).to(self.device)).cpu().numpy()
            self._poi_embeddings = {
                p["id"]: vec.astype(np.float32) for p, vec in zip(pois, vecs)
            }
            self._indexed_pois = {p["id"]: p for p in pois}
            self._lexical_index = None

    def encode_single_poi(self, poi: Dict[str, Any]) -> np.ndarray:
        with self._lock:
            feat = self.fe.transform_pois([poi])
            with torch.no_grad():
                vec = self.model.encode_poi(torch.from_numpy(feat).to(self.device)).cpu().numpy()[0]
            self._poi_embeddings[poi["id"]] = vec.astype(np.float32)
            self._indexed_pois[poi["id"]] = poi
            self._lexical_index = None
            return vec

    def remove_poi(self, poi_id: str) -> None:
        with self._lock:
            self._poi_embeddings.pop(poi_id, None)
            self._indexed_pois.pop(poi_id, None)
            self._lexical_index = None

    def encode_context(self, ctx: Dict[str, Any]) -> np.ndarray:
        feat = self.fe.transform_contexts([ctx])
        with torch.no_grad():
            vec = self.model.encode_context(torch.from_numpy(feat).to(self.device)).cpu().numpy()[0]
        return vec.astype(np.float32)

    def poi_embedding(self, poi_id: str) -> np.ndarray:
        with self._lock:
            return self._poi_embeddings[poi_id]

    def recommend(
        self,
        ctx: Dict[str, Any],
        pois: List[Dict[str, Any]],
        top_k: int = 12,
        enforce_open_window: bool = False,
        only_night_economy: bool = False,
        enforce_categories: bool = False,
        max_cost_vnd: Optional[int] = None,
        include_minor: bool = False,
    ) -> List[Dict[str, Any]]:
        """Score & rank POIs using Two-Tower Contrastive Cosine Similarity + Explainable Reasoning.

        Minor sights (`suggest: False`, such as statues) are left out unless the user names them.
        """
        if not include_minor:
            pois = [p for p in pois if p.get("suggest") is not False]
        with self._lock:
            missing = [p for p in pois if p["id"] not in self._poi_embeddings or p["id"] not in self._indexed_pois]
            if missing:
                feats = self.fe.transform_pois(missing)
                with torch.no_grad():
                    vecs = self.model.encode_poi(torch.from_numpy(feats).to(self.device)).cpu().numpy()
                for p, v in zip(missing, vecs):
                    self._poi_embeddings[p["id"]] = v.astype(np.float32)
                    self._indexed_pois[p["id"]] = p
                self._lexical_index = None
            if self._lexical_index is None:
                self._lexical_index = LexicalIndex(list(self._indexed_pois.values()))
            keyword_scores = self._lexical_index.scores(ctx.get("query_text", ""))

            u = self.encode_context(ctx)
            start_h = float(ctx.get("start_hour", 18.0))
            end_h = float(ctx.get("end_hour", 23.0))
            budget = float(ctx.get("budget_vnd", 500000))
            weather = ctx.get("weather", "clear")
            # Chat questions without a recognisable category carry a default list, which is not a wish
            cats_requested = ctx.get("strict_categories", True)
            pref_cats = set(ctx.get("preferred_categories", [])) if cats_requested else set()
            pref_dist = ctx.get("preferred_district", "all")

            scored: List[Tuple[float, float, float, Dict[str, Any], List[str]]] = []
            for p in pois:
                if only_night_economy and not p.get("is_night_economy", False):
                    continue
                if enforce_categories and pref_cats and p.get("category") not in pref_cats:
                    continue

                cost = int(p.get("avg_cost_vnd", 0))
                if max_cost_vnd is not None and cost > max_cost_vnd:
                    continue

                overlap = poi_open_overlap(start_h, end_h, float(p["open_hour"]), float(p["close_hour"]))
                if enforce_open_window and overlap < 0.45:
                    continue

                v = self._poi_embeddings[p["id"]]
                raw_sim = float(np.dot(u, v))

                reasons: List[str] = []
                keyword_sim = keyword_scores.get(p["id"], 0.0)
                keyword_score = keyword_sim / (keyword_sim + LEXICAL_HALF_POINT)  # 0..1, saturating
                adj_score = raw_sim + LEXICAL_WEIGHT * keyword_score
                if overlap >= 0.5:
                    reasons.append("Mở cửa đúng khung giờ")
                else:
                    adj_score -= 0.35
                    reasons.append("Mở cửa ngắn trong giờ bạn đi")

                if p.get("is_night_economy") and end_h >= 20.0:
                    reasons.append("Hoạt động buổi tối")
                if keyword_score >= 0.6:
                    reasons.append("Khớp nội dung bạn tìm")
                if p.get("category") in pref_cats:
                    adj_score += 0.12
                    reasons.append("Đúng loại bạn chọn")
                elif pref_cats:
                    adj_score -= 0.25

                eff_cap = max_cost_vnd if max_cost_vnd is not None else budget * 0.8
                if cost <= eff_cap:
                    reasons.append("Trong ngân sách" if cost > 0 else "Miễn phí")
                else:
                    adj_score -= 0.25

                if weather == "rainy" and p.get("indoor"):
                    reasons.append("Trong nhà, không lo mưa")
                if pref_dist != "all" and in_area(p, pref_dist):
                    adj_score += 0.10
                    reasons.append(pref_dist if pref_dist == p.get("ward") else f"Khu {pref_dist}")

                # Shown to users: the general fit, moved towards 100% by how well the wording matches
                fit = max(0.0, min(1.0, (adj_score - LEXICAL_WEIGHT * keyword_score + 0.35) / 1.15))
                match_pct = max(15.0, min(99.5, round((fit + (1.0 - fit) * 0.7 * keyword_score) * 100.0, 1)))
                if not in_area(p, pref_dist):
                    adj_score -= LEXICAL_WEIGHT  # a chosen area outranks any keyword match
                scored.append((adj_score, raw_sim, match_pct, p, reasons))

            scored.sort(key=lambda x: x[0], reverse=True)

            results: List[Dict[str, Any]] = []
            for adj_score, raw_sim, match_pct, p, reasons in scored[:top_k]:
                results.append(
                    {
                        "poi": p,
                        "cosine_similarity": round(raw_sim, 4),
                        "score": round(adj_score, 4),
                        "match_percent": match_pct,
                        "reasons": reasons[:4],
                    }
                )
            return results

    def knows_topic(self, question: str) -> bool:
        """False when the question has specific words and none of them describes any place."""
        with self._lock:
            if self._lexical_index is None:
                self._lexical_index = LexicalIndex(list(self._indexed_pois.values()))
            return self._lexical_index.knows(question)

    def load_metrics(self) -> Dict[str, Any]:
        metrics_path = self.checkpoint_dir / "metrics.json"
        if not metrics_path.exists():
            return {}
        with metrics_path.open("r", encoding="utf-8") as f:
            return json.load(f)
