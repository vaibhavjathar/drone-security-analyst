"""
Keeps track of the last 10 events (sliding window) so the agent knows what 
just happened, and also counts how many times each object appears across 
the whole session. Helps spot patterns like "wait, that truck was here twice 
today" — which is exactly the kind of thing security should care about.
"""

from collections import deque
from typing import Dict, List, Any


class ContextManager:
    """Tracks recent events in a sliding window and counts object appearances across the session."""

    def __init__(self, window_size: int = 10):
        self.window_size = window_size
        self.window: deque = deque(maxlen=window_size)
        self.session_events: List[Dict[str, Any]] = []

        # Tracks how many times each keyword appeared across the whole session
        # e.g. {"truck": 3, "person": 7, "vehicle": 5}
        self.object_counts: Dict[str, int] = {}

    # ──────────────────────────────────────────────
    # Core methods
    # ──────────────────────────────────────────────

    def add_event(self, event: Dict[str, Any]) -> None:
        """Add an event — it goes into the sliding window and the full history."""
        self.window.append(event)
        self.session_events.append(event)
        self._update_object_counts(event)

    def get_context_summary(self) -> str:
        """Build a readable summary of the last few events — agent reads this to know what just happened."""
        if not self.window:
            return "No previous events in this session."

        # list recent stuff
        lines = []
        for evt in self.window:
            activity = evt.get("activity", evt.get("description", "")[:60])
            lines.append(
                f"  [{evt.get('timestamp', '?')}] {evt.get('location', '?')}: "
                f"{activity}"
            )

        # mention objects we saw more than once — that matters
        if self.object_counts:
            repeats = {k: v for k, v in self.object_counts.items() if v > 1}
            if repeats:
                repeat_str = ", ".join(
                    f"{k} ({v}x)" for k, v in sorted(repeats.items(),
                                                       key=lambda x: -x[1])
                )
                lines.append(f"Repeated detections today: {repeat_str}")

        lines.append(f"Total frames processed this session: {len(self.session_events)}")
        return "\n".join(lines)

    def get_object_count(self, keyword: str) -> int:
        """
        Returns how many times a keyword (e.g. 'truck') has appeared
        across the whole session. Case-insensitive partial match.
        """
        keyword_lower = keyword.lower()
        total = 0
        for key, count in self.object_counts.items():
            if keyword_lower in key.lower():
                total += count
        return total

    def get_repeat_objects(self, threshold: int = 2) -> Dict[str, int]:
        """
        Returns all objects that have appeared >= threshold times in the session.
        Useful for pattern detection: "vehicle appeared 3 times today, flag as anomaly".

        Args:
            threshold: minimum count to include in results (default 2)

        Returns:
            Dict of {object_name: count} for all objects meeting threshold
        """
        return {k: v for k, v in self.object_counts.items() if v >= threshold}

    def get_all_session_events(self) -> List[Dict[str, Any]]:
        """Returns the full list of events logged this session."""
        return self.session_events

    def get_alert_events(self) -> List[Dict[str, Any]]:
        """Returns only events that triggered alerts."""
        return [e for e in self.session_events if e.get("is_alert", False)]

    # ──────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────

    def _update_object_counts(self, event: Dict[str, Any]) -> None:
        """
        Updates running object count from an event dict.
        Looks in both 'objects' (post-analysis) and 'description' (raw frame).
        """
        objects_field = event.get("objects", "")
        if isinstance(objects_field, list):
            tokens = [o.lower().strip() for o in objects_field]
        elif isinstance(objects_field, str) and objects_field:
            tokens = [t.lower().strip() for t in objects_field.split(",")]
        else:
            # Fall back to keywords in the raw description
            description = event.get("description", "").lower()
            tokens = []
            for keyword in ["truck", "car", "vehicle", "person", "van", "motorcycle"]:
                if keyword in description:
                    tokens.append(keyword)

        for token in tokens:
            if token:
                self.object_counts[token] = self.object_counts.get(token, 0) + 1
