"""Read-only fleet health review. Thresholds are demonstration values."""
import json
import sqlite3
from contextlib import closing
from math import asin, cos, radians, sin, sqrt
from threading import Lock
from collections import deque
from pydantic import BaseModel, Field, AwareDatetime


class Sample(BaseModel):
    device: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    timestamp: AwareDatetime
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    battery: float = Field(ge=0, le=100)
    altitude: float = Field(ge=-1000, le=20000)


def evaluate(previous, point):
    reasons = []
    if point.battery <= 20:
        reasons.append("Battery at or below 20%")
    if previous is not None:
        dt = (point.timestamp - previous.timestamp).total_seconds()
        if dt <= 0:
            raise ValueError("Out-of-order observation")
        if dt > 60:
            reasons.append("Sampling gap over 60 seconds")
        lat1, lat2 = radians(previous.latitude), radians(point.latitude)
        delta = radians(point.longitude - previous.longitude)
        h = sin((lat2-lat1)/2)**2 + cos(lat1)*cos(lat2)*sin(delta/2)**2
        speed = 12742000 * asin(min(1, sqrt(h))) / dt
        if speed > 50:
            reasons.append("Apparent GPS displacement exceeds 50 m/s")
        if abs(point.altitude - previous.altitude) / dt > 15:
            reasons.append("Altitude changes faster than 15 m/s")
        if previous.battery - point.battery >= 10 and dt <= 60:
            reasons.append("Battery dropped at least 10 points within one minute")
    return reasons


class Fleet:
    def __init__(self, path=None):
        self.last = {}
        self.rows = deque(maxlen=500)
        self.lock = Lock()
        self.path = path
        if path:
            self._restore()

    def _restore(self):
        # Store the two most recent checkpoints separately from the original
        # append-only events. One always predates the visible 500-row window.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS readings (id INTEGER PRIMARY KEY, sample TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS fleet_checkpoints "
                       "(id INTEGER PRIMARY KEY, devices TEXT NOT NULL)")
            last = db.execute("SELECT coalesce(max(id), 0) FROM readings").fetchone()[0]
            saved = db.execute("SELECT id, devices FROM fleet_checkpoints WHERE id <= ? "
                               "ORDER BY id DESC LIMIT 1", (last - self.rows.maxlen,)).fetchone()
            after = 0
            if saved:
                after, devices = saved
                self.last = {name: Sample.model_validate(data)
                             for name, data in json.loads(devices).items()}
            for seq, raw in db.execute("SELECT id, sample FROM readings WHERE id > ? ORDER BY id", (after,)):
                point = Sample.model_validate_json(raw)
                row = self._row(point)
                self.last[point.device] = point
                self.rows.append(row)
                if seq % self.rows.maxlen == 0:
                    self._checkpoint(db, seq, self.last)

    def _checkpoint(self, db, seq, devices):
        snapshot = {name: item.model_dump(mode="json") for name, item in devices.items()}
        db.execute("INSERT OR REPLACE INTO fleet_checkpoints VALUES (?, ?)", (seq, json.dumps(snapshot)))
        db.execute("DELETE FROM fleet_checkpoints WHERE id < ?", (seq - self.rows.maxlen,))

    def _row(self, point):
        reasons = evaluate(self.last.get(point.device), point)
        return {"device": point.device, "timestamp": point.timestamp.isoformat(),
                "battery": point.battery, "altitude": point.altitude, "reasons": reasons}

    def observe(self, point):
        with self.lock:
            last = self.last.get(point.device)
            if last is None and len(self.last) >= 100:
                raise ValueError("Demo device capacity reached")
            if last == point:
                return {"duplicate": True}
            row = self._row(point)
            if self.path:
                with closing(sqlite3.connect(self.path)) as db, db:
                    seq = db.execute("INSERT INTO readings(sample) VALUES (?)",
                                     (point.model_dump_json(),)).lastrowid
                    if seq % self.rows.maxlen == 0:
                        self._checkpoint(db, seq, {**self.last, point.device: point})
            self.last[point.device] = point
            self.rows.append(row)
            return row


def demo():
    fleet = Fleet()
    for index in range(12):
        for name in ("north", "south"):
            fleet.observe(Sample(device=name, timestamp=f"2026-01-01T12:00:{index*5:02}Z",
                                 latitude=28.61, longitude=77.2 + (0.01 if index >= 9 and name == "south" else 0),
                                 battery=86-index*2 if name == "north" else 54-index*2-(15 if index >= 8 else 0),
                                 altitude=30 + index))
    return list(fleet.rows)
