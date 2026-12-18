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
    next(x for x in app.radio if x.label == "Severity").set_value("Critical").run(timeout=30)
    assert not app.exception
    assert all("Critical" in row.value for row in app.subheader)

    app.sidebar.radio[0].set_value("Fleet health").run(timeout=30)
    assert not app.exception
    assert app.metric[0].value == "2"


def test_fleet(monkeypatch):
    from fastapi.testclient import TestClient
    from src import telemetry
    monkeypatch.setattr(telemetry, "fleet", telemetry.Fleet())
    client = TestClient(telemetry.app)
    row = dict(device="a", timestamp="2026-01-01T00:00:00Z", latitude=0, longitude=0,
               battery=65, altitude=30)
    post = lambda **kw: client.post("/observations", json={**row, **kw})
    assert not post().json()["reasons"]
    assert post().json()["duplicate"]
    assert post(latitude=100).status_code == 422
    assert not post(device="b", longitude=10).json()["reasons"]
    assert len(post(timestamp="2026-01-01T00:00:01Z", longitude=1, battery=15, altitude=90).json()["reasons"]) == 4
    assert post().status_code == 409
    assert len(client.get("/observations").json()) == 3


def test_bounded_sampling_and_local_labels(tmp_path, monkeypatch):
    from src import live_review
    path = str(tmp_path / "demo.avi")
    video = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 2, (64, 64))
    for _ in range(12):
        video.write(np.zeros((64, 64, 3), dtype=np.uint8))
    video.release()
    rows = list(live_review.frames(path, 99))
    assert len(rows) == 8 and len({i for i, _ in rows}) == 8
    monkeypatch.setattr(live_review.subprocess, "run", Mock(return_value=Mock(stdout=b"[]")))
    assert live_review.describe(rows[0][1]) == {"model":"Apple Vision", "labels":[]}


def test_telemetry_restart(tmp_path):
    from src.telemetry import Fleet, Sample
    path = str(tmp_path / "readings.db")
    point = Sample(device="d",timestamp="2026-01-01T00:00:00Z",latitude=2,longitude=3,battery=10,altitude=4)
    Fleet(path).observe(point)
    again = Fleet(path)
    assert again.observe(point)["duplicate"]
    assert len(again.rows) == 1 and again.rows[0]["reasons"]


def test_extractive_selection(monkeypatch):
    from src import live_review
    mock = Mock()
    mock.json.return_value = {"choices":[{"message":{"content":"2, 99, 1, vehicle is stationary"}}]}
    monkeypatch.setattr(live_review.httpx, "post", Mock(return_value=mock))
    rows = [{"frame":44,"labels":[{"label":"car"},{"label":"street"}]}]
    assert live_review.summarize(rows) == "Frame 44 · street, car"
    mock.json.return_value["choices"][0]["message"]["content"] = "No match"
    assert "No verifiable" in live_review.summarize(rows)
