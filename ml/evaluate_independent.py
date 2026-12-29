"""Benchmark on hand-written questions that share nothing with the training data.

The test split of `train.py` is produced by the same personas and scoring rule as the training
data, so it mostly measures how well the model learned that rule. Here the questions are written by
hand (data/eval/independent_queries.json), each with its own definition of a correct answer, and go
through the same parser as real chat messages.

Run (after ml/train.py, which also calls it):
    python ml/evaluate_independent.py
"""

from __future__ import annotations

import json
import math
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, List

import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.features import context_to_text, poi_to_text
from ml.inference import ContrastiveRecommender, poi_open_overlap
from ml.rag_assistant import RAGTourismAssistant, parse_context_from_message

QUERIES_PATH = ROOT_DIR / "data" / "eval" / "independent_queries.json"
POIS_PATH = ROOT_DIR / "data" / "processed" / "hanoi_pois.json"
METRICS_PATH = ROOT_DIR / "ml" / "checkpoints" / "metrics.json"
TOP_K = 4  # the assistant shows four places


def is_relevant(poi: Dict[str, Any], rule: Dict[str, Any]) -> bool:
    if "categories" in rule and poi["category"] not in rule["categories"]:
        return False
    if "district" in rule and poi["district"] != rule["district"]:
        return False
    if "max_cost_vnd" in rule and poi["avg_cost_vnd"] > rule["max_cost_vnd"]:
        return False
    if "indoor" in rule and poi["indoor"] != rule["indoor"]:
        return False
    if "open_between" in rule:
        start, end = rule["open_between"]
        if poi_open_overlap(start, end, poi["open_hour"], poi["close_hour"]) < 0.5:
            return False
    if "match" in rule:
        text = unicodedata.normalize("NFC", " | ".join([poi["name"], poi["name_en"], *poi["tags"], ""])).lower()
        if not re.search(rule["match"], text):
            return False
    return True


def _score(ranked_ids: List[str], relevant: set[str]) -> Dict[str, float]:
    hits = [poi_id in relevant for poi_id in ranked_ids[:TOP_K]]
    first = next((rank for rank, hit in enumerate(hits, start=1) if hit), None)
    possible = min(TOP_K, len(relevant))
    ideal = sum(1.0 / math.log2(r + 1) for r in range(1, possible + 1))
    return {
        "hit_at_4": float(any(hits)),
        "recall_at_4": sum(hits) / possible,
        "mrr_at_4": 1.0 / first if first else 0.0,
        "ndcg_at_4": sum(1.0 / math.log2(r + 1) for r, hit in enumerate(hits, start=1) if hit) / ideal,
    }


def evaluate(recommender: ContrastiveRecommender, pois: List[Dict[str, Any]], split: str = "test") -> Dict[str, Any]:
    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))[split]
    assistant = RAGTourismAssistant(recommender)
    recommender.refresh_poi_embeddings(pois)
    all_pois = pois
    pois = [p for p in pois if p.get("suggest") is not False]  # minor sights only count when asked for by name
    ids = [p["id"] for p in pois]
    fe = recommender.fe
    poi_tfidf = fe.encode_tfidf_raw([poi_to_text(p) for p in pois])
    poi_vectors = np.stack([recommender.poi_embedding(p["id"]) for p in pois])
    popularity = np.array([(p.get("rating") or 0.0, p.get("review_count") or 0) for p in pois])
    by_popularity = [ids[i] for i in np.lexsort((-popularity[:, 1], -popularity[:, 0]))]

    def order(scores: np.ndarray) -> List[str]:
        return [ids[i] for i in np.argsort(-scores, kind="stable")]

    systems: Dict[str, Callable[[str], List[str]]] = {
        "popularity_baseline": lambda text: by_popularity,
        "tfidf_content_baseline": lambda text: order(
            (poi_tfidf @ fe.encode_tfidf_raw([context_to_text(parse_context_from_message(text))]).T).toarray()[:, 0]
        ),
        "two_tower_contrastive_learning": lambda text: order(
            poi_vectors @ recommender.encode_context(parse_context_from_message(text))
        ),
        "full_assistant": lambda text: [r["poi"]["id"] for r in assistant.retrieve(text, all_pois)[1]],
    }

    per_query, totals = [], {name: [] for name in systems}
    for item in queries:
        relevant = {p["id"] for p in pois if is_relevant(p, item["relevant_if"])}
        relevant = relevant or {p["id"] for p in all_pois if is_relevant(p, item["relevant_if"])}
        if not relevant:
            raise ValueError(f"{item['id']} has no correct answer in the dataset: {item['query']}")
        row = {"id": item["id"], "relevant": len(relevant)}
        for name, rank in systems.items():
            scores = _score(rank(item["query"]), relevant)
            totals[name].append(scores)
            row[name] = round(scores["ndcg_at_4"], 3)
        per_query.append(row)

    return {
        "queries": len(queries),
        "results": {
            name: {k: round(float(np.mean([r[k] for r in rows])), 4) for k in rows[0]}
            for name, rows in totals.items()
        },
        "per_query_ndcg_at_4": per_query,
    }


def run_and_save() -> Dict[str, Any]:
    pois = json.loads(POIS_PATH.read_text(encoding="utf-8"))
    report = evaluate(ContrastiveRecommender(), pois)
    metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    metrics["independent_benchmark"] = report
    METRICS_PATH.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n=== Independent hand-written questions ===")
    print(json.dumps(report["results"], ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    run_and_save()
