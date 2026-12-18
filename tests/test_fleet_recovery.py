from datetime import datetime, timedelta, timezone
import sqlite3
from contextlib import closing
from unittest.mock import patch

import pytest
from src.fleet import Fleet, Sample, evaluate


def sample(i, device="north"):
    return Sample(device=device, timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=i),
                  latitude=0, longitude=0, battery=80 if i < 1002 else 47, altitude=35)


def test_upgrade_existing_history_and_replay_recent_window(tmp_path):
    path = tmp_path / "fleet.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE readings (id INTEGER PRIMARY KEY, sample TEXT NOT NULL)")
        db.executemany("INSERT INTO readings(sample) VALUES (?)",
                       [(sample(i, "south" if i == 1 else "north").model_dump_json(),)
                        for i in range(1, 1501)])
    migrated = Fleet(path)
    migrated.observe(sample(1501))
    with patch("src.fleet.evaluate", wraps=evaluate) as score:
        recovered = Fleet(path)
        assert score.call_count == 501
    assert recovered.rows == migrated.rows
    assert "Battery dropped" in recovered.rows[0]["reasons"][0]
    assert recovered.observe(sample(1, "south")) == {"duplicate": True}
    assert recovered.observe(sample(1600, "south"))["reasons"][0].startswith("Sampling gap")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM readings").fetchone()[0] == 1502
        assert db.execute("SELECT count(*) FROM fleet_checkpoints").fetchone()[0] == 2


def test_failed_write_does_not_advance_memory(tmp_path):
    path = tmp_path / "fleet.db"
    fleet = Fleet(path)
    fleet.observe(sample(1))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TRIGGER fail BEFORE INSERT ON readings BEGIN SELECT RAISE(ABORT, 'test'); END")
    with pytest.raises(sqlite3.IntegrityError):
        fleet.observe(sample(2))
    assert fleet.last["north"] == sample(1)
    assert len(fleet.rows) == 1
