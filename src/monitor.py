"""Passive observation only. Never issue flight or enforcement commands."""
import math
from collections import defaultdict
from datetime import datetime


def assess(frame, analysis, rules, repeats=None):
    alerts = rules.check(frame, analysis, repeat_objects=repeats)
    reasons = []
    if "visual analysis unavailable" in frame["description"].lower():
        reasons.append("No visual evidence available")
    for field, lower, upper in (("latitude", -90, 90), ("longitude", -180, 180),
                                ("altitude", -1000, 20000), ("battery_pct", 0, 100)):
        value = frame.get(field)
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or not lower <= value <= upper:
            reasons.append(f"Invalid {field}")
        elif field == "battery_pct" and value <= 20:
            reasons.append(f"Low battery reading ({value}%)")
    for reason in reasons:
        alerts.append(dict(rule="sensor_health", description=reason, severity="warning",
                           timestamp=frame["timestamp"], location=frame["location"]))
    return alerts


def record(logger, frame, analysis, alerts):
    risk = analysis.get("risk_level", "low")
    if any(a["severity"] == "critical" for a in alerts):
        risk = "high"
    elif alerts and risk != "high":
        risk = "medium"
    analysis["risk_level"] = risk
    logger.log_event(frame_id=frame["frame_id"], timestamp=frame["timestamp"],
                     location=frame["location"], objects=analysis.get("objects", []),
                     activity=analysis.get("activity", ""), risk_level=risk,
                     is_alert=bool(alerts), alert_message=alerts[0]["description"] if alerts else None,
                     latitude=frame.get("latitude"), longitude=frame.get("longitude"),
                     altitude=frame.get("altitude"), rule_alerts=alerts)


def incidents(rows):
    """Group nearby findings while retaining every evidence reference in order."""
    result, latest = [], {}
    for row in rows:
        key = (row["device"], row["location"], row["rule"], row["severity"])
        stamp = datetime.strptime(row["timestamp"][:5], "%H:%M")
        minute = stamp.hour * 60 + stamp.minute
        last = latest.get(key)
        if not last or not 0 <= minute - last[0] <= 2:
            item = {**row, "frames": []}
            result.append(item)
        else:
            item = last[1]
        item["frames"].append(row["frame_id"])
        latest[key] = minute, item
    return result
