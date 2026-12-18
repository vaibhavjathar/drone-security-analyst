"""
alert_engine.py
---------------
Rule-based alert engine designed for Indian property security. Runs
deterministically against every frame — fires regardless of what the LLM
decides, ensuring critical alerts are never missed.

Philosophy: "Alert kam aayein, lekin jo aaye woh sahi aaye."
The system should behave like a sharp chowkidar who watches everything but
only wakes the owner for genuine threats. No alert fatigue.

Three tiers:
  TIER 1 — CRITICAL  (wake the owner, immediate action)
    1. Boundary breach    : climbing/cutting fence, wall, gate — any hour
    2. Forced entry       : gate/door/window forced open or tampered
    3. Fire / smoke       : property damage risk
    4. Intruder on property at night : person INSIDE property boundary 22:00–06:00

  TIER 2 — WARNING   (check when you can, logged with notification)
    5. Person loitering near entry point at night — lingering, not just walking past
    6. Stationary unknown vehicle at night — parked, no lights, near gate
    7. Repeat vehicle sighting — same vehicle circling 3+ times (recce pattern)
    8. Group gathering near boundary at night — 3+ people near wall after 22:00
    9. Person running near property — unusual behaviour near secure perimeter

  TIER 3 — LOG ONLY  (no notification, just record)
    Everything else: daytime traffic, deliveries, animals, weather, pedestrians
    passing by, neighbours, vendors, normal activity. The system watches and
    records but does NOT bother the owner.
"""

import re
from typing import List, Dict, Any, Optional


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
    """Evaluates each frame against security rules tuned for Indian property monitoring."""

    def check(
        self,
        frame: Dict[str, Any],
        analysis: Dict[str, Any],
        repeat_objects: Optional[Dict[str, int]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Runs all rules against a frame + its VLM analysis.

        Returns list of alert dicts. Empty list = normal activity (Tier 3).
        """
        alerts: List[Dict[str, Any]] = []
        ts       = frame.get("timestamp", "00:00")
        location = frame.get("location", "unknown")
        night    = _is_night(ts)

        objects_raw = analysis.get("objects", [])
        objects_str = (
            ", ".join(objects_raw) if isinstance(objects_raw, list)
            else str(objects_raw)
        ).lower()
        activity    = analysis.get("activity", "").lower()
        risk_level  = analysis.get("risk_level", "low").lower()
        description = frame.get("description", "").lower()

        # combined text for keyword scanning
        all_text = f"{description} {activity} {objects_str}"

        # =====================================================================
        # TIER 1 — CRITICAL (wake the owner)
        # =====================================================================

        # ── Rule 1: Boundary breach — climbing/cutting fence, wall, gate ──
        boundary_keywords = ["climb", "climbing", "scaling", "jump", "jumping",
                             "cut fence", "cutting fence", "cutting wire",
                             "breach", "breaching", "over the wall",
                             "over the fence", "through the fence"]

        if any(k in all_text for k in boundary_keywords):
            alerts.append({
                "rule":        "boundary_breach",
                "severity":    "critical",
                "timestamp":   ts,
                "location":    location,
                "description": f"BOUNDARY BREACH: Someone attempting to scale/cut boundary at {location}.",
                "confidence":  0.95,
            })

        # ── Rule 2: Forced entry — gate/door/window tampered or forced ────
        forced_entry_keywords = ["tamper", "tampering", "forced", "forcing",
                                 "pry", "prying", "break", "breaking",
                                 "smash", "smashing", "compromised",
                                 "lock broken", "lock cut", "door forced",
                                 "gate forced", "window broken"]

        if any(re.search(r"\b" + re.escape(k) + r"\b", all_text) for k in forced_entry_keywords):
            alerts.append({
                "rule":        "forced_entry",
                "severity":    "critical",
                "timestamp":   ts,
                "location":    location,
                "description": f"FORCED ENTRY: Tamper/force detected at {location}.",
                "confidence":  0.95,
            })

        # ── Rule 3: Fire / smoke detected ─────────────────────────────────

        fire_text = re.sub(r"\b(?:no|without) (?:visible )?(?:fire|smoke|flames?)(?: or (?:fire|smoke|flames?))?\b", "", all_text)
        if re.search(r"\b(?:fire|flames?|smoke|burning|blaze|arson)\b", fire_text):
            alerts.append({
                "rule":        "fire_smoke",
                "severity":    "critical",
                "timestamp":   ts,
                "location":    location,
                "description": f"FIRE/SMOKE: Possible fire or smoke detected at {location}.",
                "confidence":  0.90,
            })

        # ── Rule 4: Intruder on property at night ─────────────────────────
        # Person detected INSIDE property (near gate, entrance, garage, etc.)
        # at night — not just passing on the road outside
        person_keywords = ["person", "individual", "figure", "human",
                           "hoodie", "man", "woman", "intruder", "someone"]
        inside_keywords  = ["inside", "on property", "within", "entered",
                            "trespassing", "trespass", "near gate",
                            "near entrance", "near door", "near garage",
                            "approaching", "at the gate", "at gate",
                            "at entrance", "in compound", "in premises"]

        has_person = any(k in all_text for k in person_keywords)
        is_inside  = any(k in all_text for k in inside_keywords)

        if night and has_person and is_inside:
            # don't double-alert if boundary breach or forced entry already fired
            if not any(a["rule"] in ("boundary_breach", "forced_entry") for a in alerts):
                alerts.append({
                    "rule":        "intruder_night",
                    "severity":    "critical",
                    "timestamp":   ts,
                    "location":    location,
                    "description": f"INTRUDER: Person detected on property at {location}, {ts}.",
                    "confidence":  0.90,
                })

        # =====================================================================
        # TIER 2 — WARNING (check when you can)
        # =====================================================================

        # ── Rule 5: Person loitering near entry point at night ────────────
        loiter_keywords = ["loitering", "lingering", "standing", "waiting",
                           "lurking", "pacing", "stationary", "hasn't moved",
                           "same spot", "still there"]

        has_loitering = any(k in all_text for k in loiter_keywords)

        if night and has_person and has_loitering:
            if not alerts:  # don't pile warnings on top of critical alerts
                alerts.append({
                    "rule":        "night_loitering",
                    "severity":    "warning",
                    "timestamp":   ts,
                    "location":    location,
                    "description": f"Person loitering near {location} at {ts}. Lingering behaviour detected.",
                    "confidence":  0.85,
                })

        # ── Rule 6: Stationary unknown vehicle at night ───────────────────
        vehicle_keywords = ["vehicle", "truck", "car", "van", "motorcycle",
                            "suv", "auto", "rickshaw", "bike", "scooter"]
        parked_keywords  = ["parked", "stationary", "stopped", "engine off",
                            "no lights", "without lights", "lights off",
                            "sitting", "idling", "unattended"]
        unknown_keywords = ["unknown", "unidentified", "unfamiliar",
                            "no plates", "no number", "suspicious vehicle"]

        has_vehicle = any(k in all_text for k in vehicle_keywords)
        is_parked   = any(k in all_text for k in parked_keywords)
        is_unknown  = any(k in all_text for k in unknown_keywords)

        if night and has_vehicle and (is_parked or is_unknown):
            if not alerts:
                alerts.append({
                    "rule":        "suspicious_vehicle_night",
                    "severity":    "warning",
                    "timestamp":   ts,
                    "location":    location,
                    "description": f"Suspicious vehicle near {location} at {ts}. Parked/stationary at night.",
                    "confidence":  0.80,
                })

        # ── Rule 7: Repeat vehicle sighting (recce pattern) ──────────────
        if repeat_objects:
            vehicle_types = ["car", "truck", "van", "suv", "vehicle",
                             "motorcycle", "auto", "bike", "scooter"]
            for obj, count in repeat_objects.items():
                obj_lower = obj.lower()
                is_vehicle_obj = any(v in obj_lower for v in vehicle_types)
                if is_vehicle_obj and count == 3 and obj_lower in objects_str:
                    alerts.append({
                        "rule":        "repeat_vehicle",
                        "severity":    "warning",
                        "timestamp":   ts,
                        "location":    location,
                        "description": f"Same vehicle '{obj}' seen {count} times — possible recce at {location}.",
                        "confidence":  0.75,
                    })

        # ── Rule 8: Group gathering near boundary at night ────────────────
        group_keywords = ["group", "multiple people", "several people",
                          "3 people", "4 people", "5 people", "crowd",
                          "gathering", "gang", "bunch of people"]

        if night and any(k in all_text for k in group_keywords):
            if not any(a["rule"] == "intruder_night" for a in alerts):
                alerts.append({
                    "rule":        "night_group",
                    "severity":    "warning",
                    "timestamp":   ts,
                    "location":    location,
                    "description": f"Group of people near {location} at {ts}. Unusual night gathering.",
                    "confidence":  0.80,
                })

        # ── Rule 9: Person running near property ─────────────────────────
        running_keywords = ["running", "sprinting", "fleeing", "rushing",
                            "dashing", "ran", "bolted"]

        if any(k in all_text for k in running_keywords) and has_person:
            if not alerts:
                alerts.append({
                    "rule":        "person_running",
                    "severity":    "warning",
                    "timestamp":   ts,
                    "location":    location,
                    "description": f"Person running near {location} at {ts}. Unusual behaviour.",
                    "confidence":  0.70,
                })

        # =====================================================================
        # TIER 3 — LOG ONLY (no alert, just record)
        # Normal daytime activity, deliveries, animals, weather, pedestrians
        # passing by, vendors, neighbours — system records but stays silent.
        # =====================================================================
        # (returns empty list — handled by the caller)

        return alerts
