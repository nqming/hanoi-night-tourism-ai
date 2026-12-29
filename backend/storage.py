"""Thread-safe repository for Hanoi POIs supporting Admin CRUD operations.

- `POIStorage` keeps everything in the JSON dataset file (local use, Docker with a volume).
- `PostgresPOIStorage` leaves that file untouched and records admin changes in a database, for hosts
  such as Render's free plan that discard local files on every restart.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from data.wards import place_fields

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_POIS_PATH = ROOT_DIR / "data" / "processed" / "hanoi_pois.json"


class StorageWriteError(RuntimeError):
    """The change could not be saved; in-memory data is left unchanged."""


def with_ward(poi: Dict[str, Any]) -> Dict[str, Any]:
    """Records saved before the 2025 ward reform get their ward and current address."""
    return poi if poi.get("ward") else {**poi, "ward": "", **place_fields(poi)}


class POIStorage:
    backend = "file"

    def __init__(self, path: Path = DEFAULT_POIS_PATH):
        self.path = path
        self._lock = threading.RLock()
        self._pois: List[Dict[str, Any]] = []
        self.reload()

    def reload(self) -> None:
        with self._lock:
            if not self.path.exists():
                self._pois = []
                return
            with self.path.open("r", encoding="utf-8") as f:
                self._pois = [with_ward(p) for p in json.load(f)]

    def _commit(self, pois: List[Dict[str, Any]], changed_id: str, record: Optional[Dict[str, Any]]) -> None:
        """Persist first and only then swap the in-memory list, so both always agree.

        `record` is the new version of `changed_id`, or None when it was deleted.
        """
        self._save(pois, changed_id, record)
        self._pois = pois

    def _save(self, pois: List[Dict[str, Any]], changed_id: str, record: Optional[Dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tmp.open("w", encoding="utf-8") as f:
                json.dump(pois, f, ensure_ascii=False, indent=2)
            tmp.replace(self.path)
        except OSError as exc:
            raise StorageWriteError(str(exc)) from exc

    def list_all(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._pois)

    def get(self, poi_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            for p in self._pois:
                if p["id"] == poi_id:
                    return dict(p)
            return None

    def create(self, data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            poi = dict(data)
            poi["id"] = f"custom_{uuid.uuid4().hex[:8]}"
            if not poi.get("name_en"):
                poi["name_en"] = poi["name"]
            poi["source"] = "admin_created"
            self._commit([poi, *self._pois], poi["id"], poi)
            return dict(poi)

    def update(self, poi_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            for idx, p in enumerate(self._pois):
                if p["id"] == poi_id:
                    updated = dict(p)
                    for k, v in updates.items():
                        if v is not None:
                            updated[k] = v
                    self._commit([*self._pois[:idx], updated, *self._pois[idx + 1 :]], poi_id, updated)
                    return dict(updated)
            return None

    def delete(self, poi_id: str) -> bool:
        with self._lock:
            remaining = [p for p in self._pois if p["id"] != poi_id]
            if len(remaining) == len(self._pois):
                return False
            self._commit(remaining, poi_id, None)
            return True

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            by_cat: Dict[str, int] = {}
            by_dist: Dict[str, int] = {}
            by_ward: Dict[str, int] = {}
            by_source: Dict[str, int] = {}
            night_count = 0
            indoor_count = 0
            for p in self._pois:
                by_cat[p["category"]] = by_cat.get(p["category"], 0) + 1
                by_dist[p["district"]] = by_dist.get(p["district"], 0) + 1
                by_ward[p["ward"]] = by_ward.get(p["ward"], 0) + 1
                src = p.get("source", "unknown")
                by_source[src] = by_source.get(src, 0) + 1
                if p.get("is_night_economy"):
                    night_count += 1
                if p.get("indoor"):
                    indoor_count += 1
            return {
                "total_pois": len(self._pois),
                "night_economy_pois": night_count,
                "daytime_only_pois": len(self._pois) - night_count,
                "indoor_pois": indoor_count,
                "outdoor_pois": len(self._pois) - indoor_count,
                "by_category": by_cat,
                "by_ward": by_ward,
                "by_district": by_dist,
                "by_source": by_source,
            }


def apply_changes(
    base: List[Dict[str, Any]], changes: List[Tuple[str, Optional[Dict[str, Any]]]]
) -> List[Dict[str, Any]]:
    """Overlay admin changes (oldest first; None means deleted) on the shipped dataset."""
    by_id = dict(changes)
    base_ids = {p["id"] for p in base}
    added = [rec for poi_id, rec in reversed(changes) if poi_id not in base_ids and rec is not None]
    kept = [by_id.get(p["id"], p) for p in base]
    return added + [p for p in kept if p is not None]


class PostgresPOIStorage(POIStorage):
    backend = "postgres"
    _CONNECT_ATTEMPTS = 5

    def __init__(self, database_url: str, path: Path = DEFAULT_POIS_PATH):
        self._database_url = database_url
        super().__init__(path)

    def _connect(self):
        import psycopg  # only needed when a database is configured

        return psycopg.connect(self._database_url, connect_timeout=10)

    def reload(self) -> None:
        import psycopg

        with self._lock:
            super().reload()
            for attempt in range(1, self._CONNECT_ATTEMPTS + 1):
                try:
                    with self._connect() as conn:
                        conn.execute(
                            "CREATE TABLE IF NOT EXISTS poi_changes ("
                            "id text PRIMARY KEY, record jsonb, "
                            "created_at timestamptz NOT NULL DEFAULT clock_timestamp())"
                        )
                        rows = conn.execute("SELECT id, record FROM poi_changes ORDER BY created_at, id").fetchall()
                    break
                except psycopg.OperationalError as exc:
                    # A sleeping serverless database may need a few seconds to wake up. If it stays
                    # unreachable, fail: starting without the admin's changes would look like data loss.
                    if attempt == self._CONNECT_ATTEMPTS:
                        raise
                    logger.warning("Database not reachable (%s), retrying", type(exc).__name__)
                    time.sleep(attempt)
            self._pois = [with_ward(p) for p in apply_changes(self._pois, rows)]

    def _save(self, pois: List[Dict[str, Any]], changed_id: str, record: Optional[Dict[str, Any]]) -> None:
        import psycopg
        from psycopg.types.json import Jsonb

        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO poi_changes (id, record) VALUES (%s, %s) "
                    "ON CONFLICT (id) DO UPDATE SET record = EXCLUDED.record",
                    (changed_id, None if record is None else Jsonb(record)),
                )
        except psycopg.Error as exc:
            raise StorageWriteError(type(exc).__name__) from exc


def create_storage() -> POIStorage:
    """Use the database when DATABASE_URL is set, otherwise the JSON file."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    return PostgresPOIStorage(database_url) if database_url else POIStorage()
