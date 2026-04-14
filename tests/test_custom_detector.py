"""Tests for custom_detector.py — mock the Groq API."""

import os
import sys
import json
import pytest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.custom_detector import CustomDetector


class TestCustomDetector:

    @pytest.fixture
    def sample_frame(self):
        return {
            "frame_id": 1,
            "timestamp": "23:00",
            "location": "main gate",
            "description": "Person in dark hoodie carrying a backpack near main gate.",
        }

    @pytest.fixture
    def sample_analysis(self):
        return {
            "objects": ["person", "backpack"],
            "activity": "walking near gate",
            "risk_level": "high",
        }

    def test_returns_empty_when_no_rules(self, sample_frame, sample_analysis):
        """No rules = no alerts, no API calls."""
        result = CustomDetector.check_rules([], sample_frame, sample_analysis)
        assert result == []

    def test_returns_matching_alerts(self, sample_frame, sample_analysis):
        """Matched rules should produce alert dicts."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = json.dumps({
            "results": [
                {"rule_index": 0, "matched": True, "confidence": 0.9,
                 "reason": "Person has a backpack"},
                {"rule_index": 1, "matched": False, "confidence": 0.1,
                 "reason": "No vehicle seen"},
            ]
        })
        mock_client.chat.completions.create.return_value = mock_response

        rules = ["person with a backpack", "vehicle without headlights"]
        alerts = CustomDetector.check_rules(
            rules, sample_frame, sample_analysis, groq_client=mock_client
        )

        assert len(alerts) == 1
        assert alerts[0]["rule"] == "custom_rule_0"
        assert alerts[0]["confidence"] == 0.9
        assert "backpack" in alerts[0]["description"].lower()

    def test_returns_empty_on_api_failure(self, sample_frame, sample_analysis):
        """API failures should degrade gracefully — return empty list, not crash."""
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = Exception("Rate limit")

        rules = ["person with weapon"]
        alerts = CustomDetector.check_rules(
            rules, sample_frame, sample_analysis, groq_client=mock_client
        )
        assert alerts == []

    def test_alert_format_matches_alert_engine(self, sample_frame, sample_analysis):
        """Custom alerts must have the same keys as AlertEngine.check() output."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = json.dumps({
            "results": [
                {"rule_index": 0, "matched": True, "confidence": 0.85,
                 "reason": "Vehicle detected"}
            ]
        })
        mock_client.chat.completions.create.return_value = mock_response

        rules = ["unregistered vehicle"]
        alerts = CustomDetector.check_rules(
            rules, sample_frame, sample_analysis, groq_client=mock_client
        )

        assert len(alerts) == 1
        alert = alerts[0]
        # must have same keys as AlertEngine output
        for key in ["rule", "severity", "timestamp", "location", "description", "confidence"]:
            assert key in alert
        assert 0.0 <= alert["confidence"] <= 1.0

    def test_confidence_clamped_to_valid_range(self, sample_frame, sample_analysis):
        """Confidence should be clamped to [0.0, 1.0] even if LLM returns out-of-range."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = json.dumps({
            "results": [
                {"rule_index": 0, "matched": True, "confidence": 1.5,
                 "reason": "out of range"},
            ]
        })
        mock_client.chat.completions.create.return_value = mock_response

        alerts = CustomDetector.check_rules(
            ["test rule"], sample_frame, sample_analysis, groq_client=mock_client
        )
        assert alerts[0]["confidence"] == 1.0

    def test_invalid_rule_index_ignored(self, sample_frame, sample_analysis):
        """If LLM returns an out-of-bounds rule_index, it should be silently skipped."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = json.dumps({
            "results": [
                {"rule_index": 99, "matched": True, "confidence": 0.9,
                 "reason": "hallucinated rule"},
            ]
        })
        mock_client.chat.completions.create.return_value = mock_response

        alerts = CustomDetector.check_rules(
            ["only one rule"], sample_frame, sample_analysis, groq_client=mock_client
        )
        assert alerts == []
