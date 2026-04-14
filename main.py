"""
The main pipeline. Generate fake drone data, analyze each frame, check for 
security issues, store it all, and at the end print out a summary with some 
demo queries so you can see the system actually works.
"""

import argparse
import os
import sys

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # Load .env manually if dotenv is not available
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ[key.strip()] = value.strip()

from src.simulator       import DroneSimulator
from src.context_manager import ContextManager
from src.vlm_analyzer    import analyze_frame
from src.alert_engine    import AlertEngine
from src.logger          import EventLogger
from src.indexer         import FrameIndexer
from src.agent           import SecurityAgent
import time

# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

DIVIDER = "─" * 60


def check_env() -> None:
    """Make sure we have the API key before we start."""
    if not os.getenv("GROQ_API_KEY"):
        print("\n❌  GROQ_API_KEY not found.")
        print("    1. Copy .env.example → .env")
        print("    2. Add your Groq API key")
        print("    3. Run again\n")
        sys.exit(1)


def print_header() -> None:
    print(f"\n{'═' * 60}")
    print("  🚁  Drone Security Analyst Agent")
    print(f"{'═' * 60}\n")
    # just banner stuff


def print_frame_result(frame: dict, analysis: dict, rule_alerts: list) -> None:
    """Pretty-print one frame with location, time, and what happened."""
    frame_id = frame["frame_id"]
    ts       = frame["timestamp"]
    location = frame["location"]
    objects  = analysis.get("objects", [])
    activity = analysis.get("activity", "")
    risk     = analysis.get("risk_level", "low")
    lat      = frame.get("latitude", 0.0)
    lon      = frame.get("longitude", 0.0)
    alt      = frame.get("altitude", 0.0)

    # table row
    print(f"  {frame_id:<8} {ts:<8} {location:<18} {risk:<8}")

    # gps + altitude
    print(f"           📍 {lat:.4f}, {lon:.4f} | Alt: {alt:.0f}m")

    # format the object list nicely
    if isinstance(objects, list) and objects:
        obj_str = ", ".join(obj.title() if isinstance(obj, str) else str(obj) for obj in objects)
    else:
        obj_str = ""

    # show alert or log
    if rule_alerts:
        # alert format
        for alert in rule_alerts:
            severity_icon = "🚨" if alert["severity"] == "critical" else "⚠️ "
            confidence = alert.get("confidence", 0.0)
            print(f"           ALERT → {severity_icon} {alert['description']} [confidence: {confidence:.2f}]")
    else:
        # log format
        if obj_str:
            print(f"           LOG   → {obj_str} spotted at {location}, {ts}.")
        else:
            print(f"           LOG   → {activity.capitalize()} at {location}, {ts}.")


def run_demo_query(indexer: FrameIndexer, logger: EventLogger) -> None:
    """Show off the semantic search feature."""
    print(f"\n{DIVIDER}")
    print("🔍  FRAME INDEX QUERY: 'show all truck events'")
    print(DIVIDER)
    results = indexer.query("show all truck events", n_results=5)
    print(indexer.format_results(results))

    print(f"\n🔍  FRAME INDEX QUERY: 'loitering at night'")
    print(DIVIDER)
    results = indexer.query("loitering at night", n_results=3)
    print(indexer.format_results(results))

    print(f"\n🔍  FRAME INDEX QUERY: 'all night events' (22:00-06:00)")
    print(DIVIDER)
    results = indexer.query_by_timerange("suspicious activity", start_hour=22, end_hour=6, n_results=5)
    print(indexer.format_results(results))


def run_qa_demo(agent: SecurityAgent, logger: EventLogger) -> None:
    """Ask the agent some questions about what it saw."""
    print(f"\n{DIVIDER}")
    print("💬  FOLLOW-UP Q&A (Bonus Feature)")
    print(DIVIDER)

    questions = [
        "What objects were seen at the main gate today?",
        "How many high-risk events occurred?",
        "Was the Ford F150 seen more than once?",
    ]

    session_events = logger.get_all_events()
    for q in questions:
        print(f"\n  Q: {q}")
        answer = agent.ask_question(q, session_events)
        print(f"  A: {answer}")


# ──────────────────────────────────────────────────────────────────────────────
# CLI argument parsing
# ──────────────────────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for simulation vs. video mode."""
    parser = argparse.ArgumentParser(
        description="Drone Security Analyst Agent — pipeline runner"
    )
    parser.add_argument(
        "--mode", choices=["simulation", "video"], default="simulation",
        help="Input mode: 'simulation' (default) or 'video'",
    )
    parser.add_argument(
        "--video", type=str, default=None,
        help="Path to video file (required when --mode video)",
    )
    parser.add_argument(
        "--interval", type=float, default=5.0,
        help="Seconds between extracted frames in video mode (default: 5)",
    )
    parser.add_argument(
        "--location", type=str, default="camera",
        help="Location label for video frames (default: 'camera')",
    )
    parser.add_argument(
        "--lat", type=float, default=0.0,
        help="Latitude for video frames (default: 0.0)",
    )
    parser.add_argument(
        "--lon", type=float, default=0.0,
        help="Longitude for video frames (default: 0.0)",
    )
    parser.add_argument(
        "--alt", type=float, default=30.0,
        help="Altitude for video frames (default: 30.0)",
    )
    parser.add_argument(
        "--start-time", type=str, default=None,
        help="Starting timestamp for video as HH:MM, e.g. --start-time 23:00 for night scenario",
    )
    parser.add_argument(
        "--rules", nargs="*", default=None,
        help='Custom detection rules, e.g. --rules "person with backpack" "open door"',
    )
    parser.add_argument(
        "--rules-file", type=str, default=None,
        help="Path to a text file with one custom rule per line",
    )

    args = parser.parse_args()

    if args.mode == "video" and not args.video:
        parser.error("--video is required when --mode is 'video'")

    return args


def _load_custom_rules(args: argparse.Namespace) -> list:
    """Load custom detection rules from CLI args or file."""
    rules = []
    if args.rules:
        rules.extend(args.rules)
    if args.rules_file and os.path.isfile(args.rules_file):
        with open(args.rules_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    rules.append(line)
    return rules


# ──────────────────────────────────────────────────────────────────────────────
# Main pipeline
# ──────────────────────────────────────────────────────────────────────────────

def main() -> None:
    args = parse_args()
    check_env()
    print_header()

    # set everything up
    context_manager = ContextManager(window_size=10)
    alert_engine    = AlertEngine()
    logger          = EventLogger(db_path="security_events.db")
    indexer         = FrameIndexer(persist_dir="./chroma_db")
    agent           = SecurityAgent(logger, indexer, context_manager)

    # choose input source
    if args.mode == "video":
        from src.video_processor import VideoProcessor
        processor = VideoProcessor(
            video_path=args.video,
            interval_sec=args.interval,
            location=args.location,
            start_time=args.start_time,
        )
        info = processor.get_video_info()
        print(f"  Video: {info['path']}")
        print(f"  Duration: {info['duration_sec']}s | Extracting ~{info['estimated_extractions']} frames\n")
        events = processor.generate_session()
        # override GPS if provided via CLI
        if args.lat != 0.0 or args.lon != 0.0:
            for e in events:
                e["latitude"] = args.lat
                e["longitude"] = args.lon
                e["altitude"] = args.alt
    else:
        events = DroneSimulator().generate_session()

    # load custom detection rules
    custom_rules = _load_custom_rules(args)
    if custom_rules:
        print(f"  Custom detection rules loaded: {len(custom_rules)}")

    print("  Components initialised. Starting session...\n")
    print(f"  {'Frame':<8} {'Time':<8} {'Location':<18} {'Risk':<8}")
    print(f"  {DIVIDER}")
    all_rule_alerts = []

    for frame in events:
        # 1. update what we remember
        context_summary = context_manager.get_context_summary()

        # mention anything we've seen before
        repeat_objects = context_manager.get_repeat_objects(threshold=2)
        repeat_context = ""
        if repeat_objects:
            repeat_str = ", ".join(f"{obj} ({count}x)" for obj, count in repeat_objects.items())
            repeat_context = f"\nRepeat detections today: {repeat_str}"

        # 2. analyze the frame
        analysis = analyze_frame(
            frame_description=frame["description"],
            context_summary=context_summary + repeat_context,
            timestamp=frame["timestamp"],
            location=frame["location"],
        )

        # 3. index for searching later
        indexer.index_frame(
            frame_id=frame["frame_id"],
            description=frame["description"],
            metadata={
                "timestamp":  frame["timestamp"],
                "location":   frame["location"],
                "objects":    analysis.get("objects", []),
                "risk_level": analysis.get("risk_level", "low"),
                "activity":   analysis.get("activity", ""),
            },
        )

        # 4. let the agent think about it
        agent.process_frame(frame, context_summary, analysis)

        # 5. check the obvious rules
        rule_alerts = alert_engine.check(
            frame, analysis,
            repeat_objects=context_manager.get_repeat_objects(threshold=3),
        )

        # 5b. check custom NL detection rules (if any)
        if custom_rules:
            from src.custom_detector import CustomDetector
            custom_alerts = CustomDetector.check_rules(
                custom_rules, frame, analysis
            )
            rule_alerts.extend(custom_alerts)

        all_rule_alerts.extend(rule_alerts)

        # 5c. override risk level based on rule engine alerts
        #     VLM might say "low" but if a CRITICAL alert fired, risk is "high"
        final_risk = analysis.get("risk_level", "low")
        if rule_alerts:
            has_critical = any(a.get("severity") == "critical" for a in rule_alerts)
            if has_critical:
                final_risk = "high"
            else:
                final_risk = "medium"
            analysis["risk_level"] = final_risk

        # 6. write it down
        logger.log_event(
            frame_id=frame["frame_id"],
            timestamp=frame["timestamp"],
            location=frame["location"],
            objects=analysis.get("objects", []),
            activity=analysis.get("activity", ""),
            risk_level=final_risk,
            is_alert=len(rule_alerts) > 0,
            alert_message=rule_alerts[0].get("description") if rule_alerts else None,
            latitude=frame.get("latitude"),
            longitude=frame.get("longitude"),
            altitude=frame.get("altitude"),
        )

        # 7. remember this for next frame
        context_manager.add_event({
            **frame,
            "objects":    analysis.get("objects", []),
            "activity":   analysis.get("activity", ""),
            "risk_level": final_risk,
            "is_alert":   len(rule_alerts) > 0,
        })

        # 8. show the user
        print_frame_result(frame, analysis, rule_alerts)

        # pause to avoid hitting API limits
        time.sleep(1.5)

    # all frames done
    print(f"\n{'═' * 60}")
    print(f"  Session complete. {len(events)} frames processed.")
    print(
        f"  Events logged: {logger.get_event_count()} | "
        f"Alerts fired: {logger.get_alert_count() + len(all_rule_alerts)}"
    )

    # bonus 1: summary
    print(f"\n{DIVIDER}")
    print("📋  SESSION SUMMARY (Bonus Feature)")
    print(DIVIDER)
    session_events = logger.get_all_events()
    try:
        summary = agent.generate_session_summary(session_events)
        print(f"  {summary}")
    except Exception:
        print("  [Warning] Session summary generation failed. Check the Streamlit dashboard for details.")

    # show the search feature
    run_demo_query(indexer, logger)

    # bonus 2: Q&A────
    try:
        run_qa_demo(agent, logger)
    except Exception:
        print(f"\n{DIVIDER}")
        print("💬  FOLLOW-UP Q&A (Bonus Feature)")
        print(DIVIDER)
        print("  [Warning] Q&A feature temporarily unavailable due to API limits.")
        print("  Please check the Streamlit dashboard for manual Q&A: streamlit run app.py")

    print(f"\n{'═' * 60}")
    print("  ✅  Run complete. Open app.py with: streamlit run app.py")
    print(f"{'═' * 60}\n")


if __name__ == "__main__":
    main()
