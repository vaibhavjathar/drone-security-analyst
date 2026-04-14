"""Tests for logger.py GPS column additions."""

import os
import sys
import sqlite3
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.logger import EventLogger


class TestLoggerGPS:

    @pytest.fixture
    def logger(self, tmp_path):
        return EventLogger(db_path=str(tmp_path / "test_gps.db"))

    def test_log_event_with_gps(self, logger):
        """GPS coordinates should be stored and returned correctly."""
        logger.log_event(
            frame_id=1, timestamp="12:00", location="garage",
            objects="truck", activity="entry", risk_level="low",
            latitude=28.6139, longitude=77.2090, altitude=30.0,
        )
        events = logger.get_all_events()
        assert len(events) == 1
        assert events[0]["latitude"] == 28.6139
        assert events[0]["longitude"] == 77.2090
        assert events[0]["altitude"] == 30.0

    def test_log_event_without_gps_defaults_to_none(self, logger):
        """Existing callers that don't pass GPS should still work (backward compat)."""
        logger.log_event(
            frame_id=1, timestamp="12:00", location="garage",
            objects="truck", activity="entry", risk_level="low",
        )
        events = logger.get_all_events()
        assert len(events) == 1
        assert events[0]["latitude"] is None
        assert events[0]["longitude"] is None
        assert events[0]["altitude"] is None

    def test_migration_on_existing_db(self, tmp_path):
        """Opening an old DB without GPS columns should auto-migrate."""
        db_path = str(tmp_path / "old.db")
        conn = sqlite3.connect(db_path)
        conn.execute("""
            CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                frame_id INTEGER, timestamp TEXT, location TEXT,
                objects TEXT, activity TEXT, risk_level TEXT,
                is_alert INTEGER DEFAULT 0, alert_message TEXT, created_at TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT, location TEXT, description TEXT,
                severity TEXT, created_at TEXT
            )
        """)
        conn.commit()
        conn.close()

        # opening should trigger migration
        logger = EventLogger(db_path=db_path)
        logger.log_event(
            frame_id=1, timestamp="12:00", location="test",
            objects="obj", activity="act", risk_level="low",
            latitude=1.0, longitude=2.0, altitude=3.0,
        )
        events = logger.get_all_events()
        assert events[0]["latitude"] == 1.0
        assert events[0]["longitude"] == 2.0
        assert events[0]["altitude"] == 3.0
