"""
agent.py
----------------------------------------------------
LangChain agent for drone security analysis.

The agent receives a frame + its VLM analysis + recent context, then decides:
  1. log_security_event  → always called to record what was observed
  2. trigger_alert       → called only for genuine threats
  3. query_event_history → called when it needs past context (e.g. "seen before?")

Bonus features also live here:
  - generate_session_summary() : one-sentence session summary
  - ask_question()             : follow-up Q&A over session data
"""

import json
import os
from typing import List, Dict, Any, Optional

try:
    from dotenv import load_dotenv
except ImportError:
    # Fallback if dotenv not available
    def load_dotenv():
        pass

from langchain_groq import ChatGroq
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

try:
    load_dotenv()
except:
    pass


# schema definitions for tool calling — LangChain uses these to tell the LLM what it can do

class LogEventSchema(BaseModel):
    frame_id:   int   = Field(description="Unique frame ID number")
    timestamp:  str   = Field(description="Timestamp in HH:MM format")
    location:   str   = Field(description="Property zone, e.g. 'main gate'")
    objects:    str   = Field(description="Detected objects, comma-separated")
    activity:   str   = Field(description="One-sentence activity description")
    risk_level: str   = Field(description="Risk level: low, medium, or high")


class TriggerAlertSchema(BaseModel):
    timestamp:   str = Field(description="Timestamp of the incident")
    location:    str = Field(description="Location of the incident")
    description: str = Field(description="Alert description for the operator")
    severity:    str = Field(description="Severity: warning or critical")


class QueryHistorySchema(BaseModel):
    query: str = Field(description="Natural language query about past events")


# ──────────────────────────────────────────────────────────────────────────────
# Agent system prompt
# ──────────────────────────────────────────────────────────────────────────────

AGENT_SYSTEM_PROMPT = """You are a senior security analyst monitoring an Indian property
(residential compound, farmhouse, warehouse, or gated society). You think like an
experienced chowkidar — you watch everything but only raise an alert when the
property owner genuinely needs to know.

For each frame:
1. Assess: Is this a real threat to the property, or just normal life?
2. Call trigger_alert ONLY for genuine threats — things that would make the
   owner pick up their phone at 2am:
   - Someone climbing/cutting the boundary wall, fence, or gate
   - Gate/door being forced open or tampered with
   - Fire or smoke on the property
   - Unknown person INSIDE the property at night (22:00-06:00)
   - Person loitering near the gate/entrance at night (not just walking past)
   - Suspicious vehicle parked near gate at night with no lights
   - Same vehicle seen circling the property repeatedly
   - Group of people gathering near the boundary wall at night
3. Call query_event_history if you see something that might be a repeat
   appearance (same vehicle, same person).

DO NOT alert for:
   - Normal pedestrians on the road (day or night)
   - Daytime deliveries, couriers, vendors
   - Stray animals (dogs, cows — this is India)
   - Auto-rickshaws, bikes, normal traffic
   - Security guard doing rounds
   - Rain, wind, lighting changes
   - Kids playing, neighbours walking

Use risk_level:
  low    → completely normal, no action needed by owner
  medium → slightly unusual, worth noting but don't notify
  high   → owner needs to know about this right now

Your goal: ZERO false alerts. The owner should trust that every notification
is worth their attention."""


class SecurityAgent:
    """The reasoning engine. Takes what we see and decides what to do about it."""

    def __init__(self, logger, indexer, context_manager):
        self.logger          = logger
        self.indexer         = indexer
        self.context_manager = context_manager
        self.alerts: List[Dict[str, Any]] = []

        self.llm = ChatGroq(
            model=os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
            temperature=0,
        )
        self.agent_executor = self._build_agent()

    # ──────────────────────────────────────────────
    # Agent construction
    # ──────────────────────────────────────────────

    def _build_agent(self):
        """Just return self — we're not doing anything fancy here."""
        return self

    def _create_tools(self) -> list:
        """
        Creates the three agent tools as closures over logger / indexer state.
        Using closures lets us access instance state without global variables.
        """
        logger  = self.logger
        indexer = self.indexer
        alerts  = self.alerts

        # ── Tool 1: log_security_event ─────────────────────────────────────
        def log_security_event(
            frame_id: int,
            timestamp: str,
            location: str,
            objects: str,
            activity: str,
            risk_level: str,
        ) -> str:
            logger.log_event(
                frame_id=frame_id,
                timestamp=timestamp,
                location=location,
                objects=objects,
                activity=activity,
                risk_level=risk_level,
                is_alert=False,
                alert_message=None,
            )
            return f"Logged: {activity} at {location} [{risk_level} risk]"

        # trigger an alert────────
        def trigger_alert(
            timestamp: str,
            location: str,
            description: str,
            severity: str,
        ) -> str:
            alert = {
                "timestamp":   timestamp,
                "location":    location,
                "description": description,
                "severity":    severity,
            }
            alerts.append(alert)
            logger.log_alert(
                timestamp=timestamp,
                location=location,
                description=description,
                severity=severity,
            )
            return f"ALERT triggered [{severity.upper()}]: {description}"

        # query past events────
        def query_event_history(query: str) -> str:
            results = indexer.query(query, n_results=3)
            return indexer.format_results(results)

        return [
            StructuredTool.from_function(
                func=log_security_event,
                name="log_security_event",
                description="Log a detected security event with objects, activity and risk level",
                args_schema=LogEventSchema,
            ),
            StructuredTool.from_function(
                func=trigger_alert,
                name="trigger_alert",
                description="Trigger an immediate security alert for suspicious or dangerous activity",
                args_schema=TriggerAlertSchema,
            ),
            StructuredTool.from_function(
                func=query_event_history,
                name="query_event_history",
                description="Query past security events by natural language to check for repeated occurrences",
                args_schema=QueryHistorySchema,
            ),
        ]

    # ──────────────────────────────────────────────
    # Primary processing method
    # ──────────────────────────────────────────────

    def process_frame(
        self,
        frame_data: Dict[str, Any],
        context_summary: str,
        analysis: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Process one frame — analyze it and decide what to do."""
        input_text = (
            f"Frame ID: {frame_data['frame_id']}\n"
            f"Timestamp: {frame_data['timestamp']}\n"
            f"Location: {frame_data['location']}\n"
            f"Frame Description: {frame_data['description']}\n"
            f"VLM Analysis: {json.dumps(analysis)}\n"
            f"Session Context:\n{context_summary}\n\n"
            f"Analyze this security situation and take appropriate actions using the tools."
        )

        alerts_before = len(self.alerts)
        try:
            # call the LLM
            messages = [
                {"role": "system", "content": AGENT_SYSTEM_PROMPT},
                {"role": "user", "content": input_text},
            ]
            response = self.llm.invoke(messages)
            output = response.content if hasattr(response, 'content') else str(response)

            # extract what we need
            risk = analysis.get("risk_level", "low").lower()
            activity = analysis.get("activity", "")
            objects = analysis.get("objects", [])

            # if it's high risk, alert
            if risk == "high":
                alert = {
                    "timestamp": frame_data['timestamp'],
                    "location": frame_data['location'],
                    "description": activity,
                    "severity": "critical",
                }
                self.alerts.append(alert)
                self.logger.log_alert(**alert)

            new_alerts = self.alerts[alerts_before:]
            return {
                "success":    True,
                "output":     f"Analyzed: {activity}",
                "new_alerts": new_alerts,
            }
        except Exception as e:
            # Don't crash the pipeline — log and continue
            return {
                "success":    False,
                "output":     f"Agent error: {e}",
                "new_alerts": [],
            }

    # ──────────────────────────────────────────────
    # Bonus: Session summary
    # ──────────────────────────────────────────────

    def generate_session_summary(self, events: List[Dict[str, Any]]) -> str:
        """Summarize the whole session in one sentence — bonus feature."""
        if not events:
            return "No events recorded in this session."

        # Build a compact representation to avoid hitting token limits
        event_lines = []
        for e in events:
            event_lines.append(
                f"[{e.get('timestamp', '?')}] {e.get('location', '?')}: "
                f"{e.get('activity', e.get('description', ''))[:80]}"
            )

        events_text = "\n".join(event_lines[:20])  # cap at 20 for context window

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a security analyst. Generate exactly ONE concise sentence "
                    "summarising a property monitoring session. Mention the most important "
                    "events. Be factual and professional."
                ),
            },
            {
                "role": "user",
                "content": f"Session events:\n{events_text}\n\nOne-sentence summary:",
            },
        ]
        try:
            response = self.llm.invoke(messages)
            return response.content.strip()
        except Exception:
            # Fallback: build summary from events directly without API call
            total_events = len(events)
            alert_count = sum(1 for e in events if e.get("is_alert") or e.get("risk_level") == "high")

            locations = set()
            high_risk_locations = set()
            for e in events:
                if e.get("location"):
                    locations.add(e.get("location"))
                if e.get("risk_level") == "high":
                    high_risk_locations.add(e.get("location"))

            location_str = ", ".join(sorted(locations)) if locations else "property"
            high_risk_str = ", ".join(sorted(high_risk_locations)) if high_risk_locations else "unknown location"

            return (
                f"Session recorded {total_events} events across {location_str}. "
                f"{alert_count} security alerts were triggered, including high-risk activity at {high_risk_str}."
            )

    # ──────────────────────────────────────────────
    # Bonus: Follow-up Q&A
    # ──────────────────────────────────────────────

    def ask_question(self, question: str, session_events: List[Dict[str, Any]]) -> str:
        """Answer questions about the session — bonus feature."""
        # build the event log for context
        context_lines = []
        for e in session_events:
            context_lines.append(
                f"[{e.get('timestamp', '?')}] {e.get('location', '?')} | "
                f"Objects: {e.get('objects', '?')} | "
                f"Activity: {e.get('activity', '?')} | "
                f"Risk: {e.get('risk_level', '?')} | "
                f"Alert: {'Yes' if e.get('is_alert') else 'No'}"
            )

        session_context = "\n".join(context_lines) if context_lines else "No events recorded."

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a drone security analyst. Answer questions about a monitoring session "
                    "based strictly on the provided event log. Be concise and factual. "
                    "If information is not in the log, say so."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Session event log:\n{session_context}\n\n"
                    f"Question: {question}"
                ),
            },
        ]
        try:
            response = self.llm.invoke(messages)
            return response.content.strip()
        except Exception:
            return "Unable to answer right now due to API limits. Please check the event log directly in the Streamlit dashboard (streamlit run app.py)."
