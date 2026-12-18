"""
Tests for all the components. I grouped them by what they test so it's easy 
to find related tests. Most of these don't need API calls since they test 
database and logic stuff. The VLM and agent tests just mock the API.
"""

import json
import os
import sys
import pytest
from unittest.mock import patch, MagicMock

# Ensure project root is on the path when running from any directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.simulator       import DroneSimulator
from src.context_manager import ContextManager
from src.alert_engine    import AlertEngine
from src.logger          import EventLogger
from src.indexer         import FrameIndexer


# reusable test data and objects

@pytest.fixture
def simulator():
    return DroneSimulator()

@pytest.fixture
def context_manager():
    return ContextManager(window_size=10)

@pytest.fixture
def alert_engine():
    return AlertEngine()

@pytest.fixture
def logger(tmp_path):
    return EventLogger(db_path=str(tmp_path / "test_events.db"))

@pytest.fixture
def indexer(tmp_path):
    # Deterministic embeddings keep Chroma integration independent of model downloads.
    import numpy as np

    class TestEncoder:
        def encode(self, text):
            return np.array([float(w in text.lower()) for w in ("truck", "person", "frame")] + [0.1])

    return FrameIndexer(persist_dir=str(tmp_path / "test_chroma"), encoder=TestEncoder())


# test the simulator

class TestSimulator:

    def test_generates_correct_frame_count(self, simulator):
        """make sure we actually get 20 frames, not 19 or 21"""
        events = simulator.generate_session()
        assert len(events) == 20, "Session should contain exactly 20 frames"

    def test_event_has_required_fields(self, simulator):
        """every frame needs frame_id, timestamp, location, and GPS coordinates"""
        events = simulator.generate_session()
        required = {"frame_id", "timestamp", "location", "description",
                    "latitude", "longitude", "altitude"}
        for event in events:
            missing = required - set(event.keys())
            assert not missing, f"Event missing fields: {missing}"

    def test_blue_ford_event_exists(self, simulator):
        """the assignment specifically asks for a Blue Ford F150 at 12:00 — make sure it's there"""
        events = simulator.generate_session()
        ford_events = [
            e for e in events
            if "ford f150" in e["description"].lower()
            or "blue ford" in e["description"].lower()
        ]
        assert len(ford_events) >= 1, "Session must include the Blue Ford F150 event"
        assert any(e["timestamp"] == "12:00" for e in ford_events)

    def test_loitering_event_exists(self, simulator):
        """assignment requires a person loitering at main gate at 00:01 — the classic alert case"""
        events = simulator.generate_session()
        loitering = [
            e for e in events
            if "loitering" in e["description"].lower()
            and e["location"] == "main gate"
        ]
        assert len(loitering) >= 1, "Session must include the midnight loitering event"
        assert any(e["timestamp"] == "00:01" for e in loitering)


# test context management

class TestContextManager:

    def test_sliding_window_max_size(self, context_manager):
        for i in range(15):
            context_manager.add_event({
                "frame_id": i, "timestamp": f"{i:02d}:00",
                "location": "gate", "objects": "person", "activity": "walking",
            })
        assert len(context_manager.window) == 10, \
            "Window should not exceed max size of 10"

    def test_all_events_kept_in_session(self, context_manager):
        for i in range(15):
            context_manager.add_event({
                "frame_id": i, "timestamp": f"{i:02d}:00",
                "location": "gate", "objects": "person", "activity": "walking",
            })
        assert len(context_manager.get_all_session_events()) == 15, \
            "Session log should keep all events, not just window"

    def test_object_count_tracks_repeats(self, context_manager):
        """count how many times we see the same object — important for pattern detection"""
        context_manager.add_event({
            "frame_id": 1, "timestamp": "12:00", "location": "garage",
            "objects": "blue truck", "activity": "entry",
        })
        context_manager.add_event({
            "frame_id": 2, "timestamp": "14:00", "location": "garage",
            "objects": "blue truck", "activity": "exit",
        })
        count = context_manager.get_object_count("truck")
        assert count >= 1, "Truck should be counted in object history"

    def test_context_summary_not_empty(self, context_manager):
        """context summary is what we send to the LLM — make sure it has stuff in it"""
        context_manager.add_event({
            "frame_id": 1, "timestamp": "12:00", "location": "main gate",
            "objects": "person", "activity": "walking",
        })
        summary = context_manager.get_context_summary()
        assert len(summary) > 0, "Context summary should not be empty"
        assert "12:00" in summary, "Summary should include the event timestamp"


# test alert rules

class TestAlertEngine:

    def _frame(self, ts, location, desc):
        return {"frame_id": 1, "timestamp": ts,
                "location": location, "description": desc}

    def _analysis(self, objects, activity, risk):
        return {"objects": objects, "activity": activity, "risk_level": risk}

    def test_midnight_loitering_triggers_alert(self, alert_engine):
        """someone standing around at midnight is always suspicious — must alert"""
        frame    = self._frame("00:01", "main gate",
                               "Person in dark hoodie loitering near main gate.")
        analysis = self._analysis(["person"], "loitering", "high")
        alerts   = alert_engine.check(frame, analysis)
        assert len(alerts) > 0, "Midnight loitering must trigger an alert"
        assert any("loitering" in a["description"].lower() or
                   "person" in a["description"].lower() for a in alerts)

    def test_no_alert_daytime_walking(self, alert_engine):
        """someone walking around at noon is fine — don't alert on normal stuff"""
        frame    = self._frame("12:00", "main gate",
                               "Employee walking to parking lot.")
        analysis = self._analysis(["person"], "walking", "low")
        alerts   = alert_engine.check(frame, analysis)
        assert len(alerts) == 0, "Daytime normal walking must NOT trigger an alert"

    def test_unknown_vehicle_at_night_triggers_warning(self, alert_engine):
        """a car at 2:30am with no lights and no ID is definitely worth alerting"""
        frame    = self._frame("02:30", "side entrance",
                               "Unknown dark vehicle parked without lights near side entrance.")
        analysis = self._analysis(["unknown vehicle"], "parked", "high")
        alerts   = alert_engine.check(frame, analysis)
        assert len(alerts) > 0, "Unknown night vehicle must trigger an alert"

    def test_tampering_triggers_alert_anytime(self, alert_engine):
        """messing with the fence or locks is always bad, day or night"""
        frame    = self._frame("14:00", "back gate",
                               "Person tampering with the back gate lock.")
        analysis = self._analysis(["person"], "tampering with lock", "high")
        alerts   = alert_engine.check(frame, analysis)
        assert len(alerts) > 0, "Tamper event must always trigger an alert"

    def test_delivery_daytime_no_alert(self, alert_engine):
        """a delivery van during work hours is expected — don't alert"""
        frame    = self._frame("10:00", "main gate",
                               "Amazon delivery van at main gate, driver scanning badge.")
        analysis = self._analysis(["delivery van"], "delivery", "low")
        alerts   = alert_engine.check(frame, analysis)
        assert len(alerts) == 0, "Routine daytime delivery must NOT trigger an alert"


# test database logging

class TestEventLogger:

    def test_truck_logged_correctly(self, logger):
        """log the Ford F150 to the database and verify it has the right timestamp and location"""
        logger.log_event(
            frame_id=6, timestamp="12:00", location="garage",
            objects="Blue Ford F150", activity="vehicle entry",
            risk_level="low", is_alert=False, alert_message=None,
        )
        events = logger.get_all_events()
        assert len(events) == 1
        assert "Ford F150" in events[0]["objects"]
        assert events[0]["location"] == "garage"
        assert events[0]["timestamp"] == "12:00"

    def test_alert_logged_separately(self, logger):
        """alerts go in their own table so we can find them easily"""
        logger.log_alert(
            timestamp="00:01", location="main gate",
            description="Person loitering at main gate, 00:01.",
            severity="critical",
        )
        alerts = logger.get_all_alerts()
        assert len(alerts) == 1
        assert alerts[0]["severity"] == "critical"
        assert "loitering" in alerts[0]["description"].lower()

    def test_query_by_object(self, logger):
        """search for frames by what we saw in them"""
        logger.log_event(
            frame_id=1, timestamp="12:00", location="garage",
            objects="Blue Ford F150 truck", activity="entry",
            risk_level="low", is_alert=False, alert_message=None,
        )
        logger.log_event(
            frame_id=2, timestamp="13:00", location="main gate",
            objects="person", activity="walking",
            risk_level="low", is_alert=False, alert_message=None,
        )
        truck_events = logger.query_by_object("Ford F150")
        assert len(truck_events) == 1, "Query by object should return only truck events"


# test frame indexing and search

class TestFrameIndexer:

    def test_indexes_and_counts(self, indexer):
        """make sure we can store and count indexed frames"""
        indexer.index_frame(
            frame_id=1,
            description="Blue Ford F150 truck at main garage",
            metadata={"timestamp": "12:00", "location": "garage", "objects": "truck"},
        )
        assert indexer.count() == 1

    def test_query_returns_relevant_result(self, indexer):
        indexer.index_frame(
            frame_id=1,
            description="Blue Ford F150 pickup truck at main gate",
            metadata={"timestamp": "12:00", "location": "main gate", "objects": "truck"},
        )
        indexer.index_frame(
            frame_id=2,
            description="Person walking near the perimeter fence",
            metadata={"timestamp": "12:05", "location": "perimeter", "objects": "person"},
        )
        results = indexer.query("show all truck events", n_results=2)
        assert results is not None
        assert len(results["documents"][0]) > 0
        top = results["documents"][0][0].lower()
        assert "truck" in top or "ford" in top, \
            "Top result for 'truck events' query should be truck-related"

    def test_upsert_does_not_duplicate(self, indexer):
        """if we index the same frame twice, it shouldn't create duplicates"""
        for _ in range(3):   # index same frame_id three times
            indexer.index_frame(
                frame_id=99,
                description="Test frame",
                metadata={"timestamp": "00:00", "location": "test"},
            )
        assert indexer.count() == 1, "Upsert must not create duplicate entries"
