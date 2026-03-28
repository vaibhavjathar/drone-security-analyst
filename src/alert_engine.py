"""
alert_engine.py
---------------
Rule-based alert engine. Runs deterministically against every frame's analysis.
This is intentionally separate from the LLM agent — rules fire regardless of
what the LLM decides, ensuring critical alerts are never missed.

Rules:
  1. Night loitering   : person + loitering + hours 22:00–06:00 → CRITICAL
  2. After-hours entry : unknown vehicle at night → WARNING
  3. Fence / tamper    : tamper keywords at any hour → CRITICAL
  4. High risk at night: any high-risk event at night → WARNING
"""

from typing import List, Dict, Any


# Night hours: 22:00–23:59 and 00:00–05:59
NIGHT_START = 22
NIGHT_END   = 6      # exclusive (06:00 is daytime)


def _is_night(timestamp: str) -> bool:
    """Returns True if the timestamp falls in the night window."""
    try:
        hour = int(timestamp.split(":")[0])
        return hour >= NIGHT_START or hour < NIGHT_END
    except (ValueError, IndexError):
        return False


class AlertEngine:
    """Evaluates each frame analysis against predefined security rules."""

    def check(
        self,
        frame: Dict[str, Any],
        analysis: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Runs all rules against a frame + its VLM analysis.

        Args:
            frame:    raw event dict (frame_id, timestamp, location, description)
            analysis: structured output from vlm_analyzer

        Returns:
            List of alert dicts. Empty list means no alert.
        """
        alerts: List[Dict[str, Any]] = []
        ts       = frame.get("timestamp", "00:00")
        location = frame.get("location", "unknown")
        night    = _is_night(ts)

        objects_raw  = analysis.get("objects", [])
        objects_str  = (
            ", ".join(objects_raw) if isinstance(objects_raw, list)
            else str(objects_raw)
        ).lower()
        activity     = analysis.get("activity", "").lower()
        risk_level   = analysis.get("risk_level", "low").lower()
        description  = frame.get("description", "").lower()

        # ── Rule 1: Loitering at night ────────────────────────────────────
        loitering_keywords = ["loitering", "standing", "lurking", "lingering"]
        person_keywords    = ["person", "individual", "figure", "human", "hoodie"]

        has_loitering = any(k in activity or k in description for k in loitering_keywords)
        has_person    = any(k in objects_str or k in description for k in person_keywords)

        if night and has_loitering and has_person:
            alerts.append({
                "rule":        "night_loitering",
                "severity":    "critical",
                "timestamp":   ts,
                "location":    location,
                "description": f"Person loitering at {location}, {ts}.",
                "confidence":  0.95,
            })

        # ── Rule 2: Unknown vehicle after hours ───────────────────────────
        vehicle_keywords = ["vehicle", "truck", "car", "van", "motorcycle", "unknown vehicle"]
        unknown_keywords = ["unknown", "unidentified", "without lights", "no lights",
                            "dark-coloured", "suspicious vehicle"]

        has_vehicle = any(k in objects_str or k in description for k in vehicle_keywords)
        is_unknown  = any(k in description or k in activity for k in unknown_keywords)

        if night and has_vehicle and is_unknown:
            alerts.append({
                "rule":        "unknown_vehicle_night",
                "severity":    "warning",
                "timestamp":   ts,
                "location":    location,
                "description": f"Unknown vehicle detected at {location}, {ts}.",
                "confidence":  0.80,
            })

        # ── Rule 3: Tamper / trespass at any hour ─────────────────────────
        tamper_keywords = ["tamper", "trespass", "breach", "break", "climb",
                           "cut", "forced", "compromised", "pry"]

        if any(k in description or k in activity for k in tamper_keywords):
            alerts.append({
                "rule":        "tamper_or_trespass",
                "severity":    "critical",
                "timestamp":   ts,
                "location":    location,
                "description": f"Possible tamper / trespass detected at {location}, {ts}.",
                "confidence":  0.90,
            })

        # ── Rule 4: High-risk event at night (catch-all) ──────────────────
        if night and risk_level == "high" and not alerts:
            alerts.append({
                "rule":        "high_risk_night",
                "severity":    "warning",
                "timestamp":   ts,
                "location":    location,
                "description": f"High-risk activity at night near {location}, {ts}.",
                "confidence":  0.70,
            })

        return alerts
