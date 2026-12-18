from unittest.mock import Mock
import cv2
import numpy as np
from pathlib import Path
from src.logger import EventLogger
from src.replay import replay
from src.video_processor import VideoProcessor
from src.monitor import incidents
from streamlit.testing.v1 import AppTest


def test_video_to_database(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    video = cv2.VideoWriter("demo.avi", cv2.VideoWriter_fourcc(*"MJPG"), 2, (64, 64))
    for _ in range(4):
        video.write(np.zeros((64, 64, 3), dtype=np.uint8))
    video.release()
    provider = Mock()
    provider.chat.completions.create.side_effect = RuntimeError("offline")
    processor = VideoProcessor("demo.avi", 1, groq_client=provider)
    db = EventLogger("test.db")
    report = replay(db, processor.extract_frames())
    assert report["frames"] == db.get_event_count() == 2
    assert db.get_alert_count() == 2
    assert len(report["incidents"]) == 1
    assert report["incidents"][0]["rule"] == "sensor_health"


def test_rule_evidence(tmp_path):
    db = EventLogger(str(tmp_path / "events.db"))
    frames = [dict(frame_id=i, timestamp="12:00", location="yard", description=text)
              for i, text in enumerate(["Breakfast near a firefly. No smoke.", "Visible smoke"])]
    frames[1]["battery_pct"] = 12
    report = replay(db, frames)
    assert {a["rule"] for a in report["incidents"]} == {"fire_smoke", "sensor_health"}
    assert db.get_alert_count() == 2
    assert not db.get_all_events()[0]["is_alert"]
    assert all(i["frames"] == [1] for i in report["incidents"])


def test_dashboard():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "review.py")).run(timeout=30)
    assert not app.exception
    assert app.metric[0].value == "20"
    app.radio[0].set_value("Critical").run()
    assert not app.exception
    assert all("Critical" in row.value for row in app.subheader)
