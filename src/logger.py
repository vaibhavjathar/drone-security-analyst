"""
Simple SQLite database that stores everything we see. Two tables: events for 
all the frames we process, and alerts for the ones that triggered alarms. 
No fancy ORM, just straight SQL — keeps it simple.
"""

import sqlite3
import json
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional


class EventLogger:
    """Write everything to SQLite so we have a permanent record."""

    def __init__(self, db_path: str = "security_events.db"):
        self.db_path = db_path
        self._init_db()

    # set up tables

    def _init_db(self) -> None:
        conn = self._conn()
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    frame_id     INTEGER,
                    timestamp    TEXT,
                    location     TEXT,
                    objects      TEXT,
                    activity     TEXT,
                    risk_level   TEXT,
                    is_alert     INTEGER DEFAULT 0,
                    alert_message TEXT,
                    created_at   TEXT,
                    latitude     REAL,
                    longitude    REAL,
                    altitude     REAL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS alerts (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp   TEXT,
                    location    TEXT,
                    description TEXT,
                    severity    TEXT,
                    created_at  TEXT
                )
            """)
            # Migration: add GPS columns if DB was created before this update
            for col in [("latitude", "REAL"), ("longitude", "REAL"), ("altitude", "REAL")]:
                try:
                    conn.execute(f"ALTER TABLE events ADD COLUMN {col[0]} {col[1]}")
                except sqlite3.OperationalError:
                    pass  # column already exists
            conn.commit()
        finally:
            conn.close()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # save stuff

    def log_event(
        self,
        frame_id: int,
        timestamp: str,
        location: str,
        objects: Any,           # list or str
        activity: str,
        risk_level: str,
        is_alert: bool = False,
        alert_message: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        altitude: Optional[float] = None,
        rule_alerts=None,
    ) -> None:
        """Persist a processed frame event."""
        # convert objects to a string if needed
        objects_str = (
            ", ".join(objects) if isinstance(objects, list) else str(objects)
        )
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO events
                   (frame_id, timestamp, location, objects, activity,
                    risk_level, is_alert, alert_message, created_at,
                    latitude, longitude, altitude)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    frame_id,
                    timestamp,
                    location,
                    objects_str,
                    activity,
                    risk_level,
                    int(is_alert),
                    alert_message,
                    datetime.now(timezone.utc).isoformat(),
                    latitude,
                    longitude,
                    altitude,
                ),
            )
            for alert in rule_alerts or []:
                conn.execute(
                    "INSERT INTO alerts (timestamp,location,description,severity,created_at) VALUES (?,?,?,?,?)",
                    (timestamp, location, alert["description"], alert["severity"],
                     datetime.now(timezone.utc).isoformat()))
            conn.commit()
        finally:
            conn.close()

    def log_alert(
        self,
        timestamp: str,
        location: str,
        description: str,
        severity: str,
    ) -> None:
        """Save an alert."""
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO alerts
                   (timestamp, location, description, severity, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    timestamp,
                    location,
                    description,
                    severity,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    # read stuff back

    def get_all_events(self) -> List[Dict[str, Any]]:
        """Get every frame we logged."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY frame_id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_all_alerts(self) -> List[Dict[str, Any]]:
        """Get all the alerts."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY timestamp ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def query_by_object(self, object_keyword: str) -> List[Dict[str, Any]]:
        """Find all frames where we saw a specific object."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE objects LIKE ? ORDER BY timestamp ASC",
                (f"%{object_keyword}%",),
            ).fetchall()
        return [dict(r) for r in rows]

    def query_by_location(self, location: str) -> List[Dict[str, Any]]:
        """Get all frames at a specific location."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE location = ? ORDER BY timestamp ASC",
                (location,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_alert_count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]

    def get_event_count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
