"""Visitors' reports that a place has closed or that its hours are wrong.

A report changes nothing by itself: the admin reads it, corrects the place and marks it as handled.
Like admin changes, reports go to the database when there is one, otherwise to a file.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List

from backend.storage import ROOT_DIR, PostgresPOIStorage, StorageWriteError

REPORTS_PATH = ROOT_DIR / "data" / "processed" / "poi_reports.json"
MAX_OPEN_REPORTS = 500


class TooManyReports(RuntimeError):
    pass


class ReportStorage:
    def __init__(self, path: Path = REPORTS_PATH):
        self.path = path
        self._lock = threading.RLock()

    def _read(self) -> List[Dict[str, Any]]:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []

    def _write(self, reports: List[Dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            raise StorageWriteError(str(exc)) from exc

    def list_open(self) -> List[Dict[str, Any]]:
        """Newest first."""
        with self._lock:
            return self._read()[::-1]

    def add(self, poi_id: str, kind: str, note: str) -> None:
        with self._lock:
            reports = self._read()
            if len(reports) >= MAX_OPEN_REPORTS:
                raise TooManyReports
            reports.append(
                {
                    "id": max((r["id"] for r in reports), default=0) + 1,
                    "poi_id": poi_id,
                    "kind": kind,
                    "note": note,
                    "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                }
            )
            self._write(reports)

    def resolve(self, report_id: int) -> bool:
        with self._lock:
            reports = self._read()
            remaining = [r for r in reports if r["id"] != report_id]
            if len(remaining) == len(reports):
                return False
            self._write(remaining)
            return True


class PostgresReportStorage(ReportStorage):
    def __init__(self, pois: PostgresPOIStorage):
        self._connect = pois._connect
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS poi_reports ("
                "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, poi_id text NOT NULL, kind text NOT NULL, "
                "note text NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp())"
            )

    def _run(self, query: str, args: tuple = ()) -> List[tuple]:
        import psycopg

        try:
            with self._connect() as conn:
                cursor = conn.execute(query, args)
                return cursor.fetchall() if cursor.description else []
        except psycopg.Error as exc:
            raise StorageWriteError(type(exc).__name__) from exc

    def list_open(self) -> List[Dict[str, Any]]:
        rows = self._run("SELECT id, poi_id, kind, note, created_at FROM poi_reports ORDER BY id DESC")
        return [
            {"id": r[0], "poi_id": r[1], "kind": r[2], "note": r[3], "created_at": r[4].isoformat(timespec="seconds")}
            for r in rows
        ]

    def add(self, poi_id: str, kind: str, note: str) -> None:
        added = self._run(
            "INSERT INTO poi_reports (poi_id, kind, note) SELECT %s, %s, %s "
            "WHERE (SELECT count(*) FROM poi_reports) < %s RETURNING id",
            (poi_id, kind, note, MAX_OPEN_REPORTS),
        )
        if not added:
            raise TooManyReports

    def resolve(self, report_id: int) -> bool:
        return bool(self._run("DELETE FROM poi_reports WHERE id = %s RETURNING id", (report_id,)))


class RateLimit:
    """At most `per_visitor` events per visitor and `total` altogether within `seconds`."""

    def __init__(self, per_visitor: int, total: int, seconds: float):
        self.per_visitor, self.total, self.seconds = per_visitor, total, seconds
        self._events: Deque[tuple] = deque()
        self._lock = threading.Lock()

    def allow(self, visitor: str) -> bool:
        now = time.monotonic()
        with self._lock:
            while self._events and now - self._events[0][0] > self.seconds:
                self._events.popleft()
            if len(self._events) >= self.total or sum(v == visitor for _, v in self._events) >= self.per_visitor:
                return False
            self._events.append((now, visitor))
            return True
