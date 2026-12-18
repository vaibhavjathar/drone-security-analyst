"""Deterministic, offline replay using the same rule and SQLite paths as video."""
from src.alert_engine import AlertEngine
from src.context_manager import ContextManager
from src.monitor import assess, incidents, record
from src.simulator import DroneSimulator
from src.vlm_analyzer import _fallback


def replay(logger, frames=None, device="Demo 01"):
    rules, context = AlertEngine(), ContextManager(window_size=10)
    findings, count = [], 0
    for frame in DroneSimulator().generate_session() if frames is None else frames:
        count += 1
        analysis = _fallback(frame["description"])
        alerts = assess(frame, analysis, rules, context.get_repeat_objects(threshold=3))
        record(logger, frame, analysis, alerts)
        context.add_event({**frame, **analysis, "is_alert": bool(alerts)})
        for alert in alerts:
            findings.append({**alert, "frame_id": frame["frame_id"], "device": device,
                             "evidence": frame["description"]})
    return {"frames": count, "findings": len(findings), "incidents": incidents(findings)}
