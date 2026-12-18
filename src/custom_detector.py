"""
Natural language custom detection rules. Users define rules in plain English
(e.g., "person carrying a backpack", "vehicle without headlights"). All rules
are evaluated in a SINGLE Groq API call per frame using JSON mode, to minimise
API usage within the free tier limits.

This mirrors FlytBase Verkos AI's "Detect Anything" pattern — operators define
what to watch for in English, and the system evaluates every frame against
those rules alongside the deterministic rule engine.
"""

import json
import os
from typing import Dict, Any, List, Optional

from groq import Groq


_client: Optional[Groq] = None

DETECTOR_SYSTEM_PROMPT = """You are a security rule evaluator. You will receive:
1. A scene description from a security camera frame
2. The VLM analysis (objects, activity, risk level)
3. A list of custom detection rules defined in plain English

For each rule, determine if it matches the current frame. Return a JSON object
with a "results" array. Each element has:
  - "rule_index": integer (0-based index of the rule)
  - "matched": boolean
  - "confidence": float 0.0-1.0
  - "reason": brief explanation (1 sentence)

Only include rules that matched (matched=true). If no rules match, return {"results": []}.

Return ONLY valid JSON."""


def _get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq()
    return _client


class CustomDetector:
    """Evaluate user-defined natural language detection rules against frames."""

    @staticmethod
    def check_rules(
        rules: List[str],
        frame: Dict[str, Any],
        analysis: Dict[str, Any],
        groq_client: Optional[Groq] = None,
    ) -> List[Dict[str, Any]]:
        """
        Check all custom rules against a single frame in one API call.

        Returns alert dicts in the same format as AlertEngine.check():
        [{"rule", "severity", "timestamp", "location", "description", "confidence"}]
        Empty list if no rules match or on API failure.
        """
        if not rules:
            return []

        client = groq_client or _get_client()

        rules_text = "\n".join(f"  {i}. {rule}" for i, rule in enumerate(rules))

        user_content = f"""Frame description: {frame.get('description', '')}
Timestamp: {frame.get('timestamp', '')}
Location: {frame.get('location', '')}

VLM Analysis:
  Objects: {json.dumps(analysis.get('objects', []))}
  Activity: {analysis.get('activity', '')}
  Risk level: {analysis.get('risk_level', 'low')}

Custom detection rules to evaluate:
{rules_text}

Return JSON with matched rules only."""

        try:
            response = client.chat.completions.create(
                model=os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
                messages=[
                    {"role": "system", "content": DETECTOR_SYSTEM_PROMPT},
                    {"role": "user",   "content": user_content},
                ],
                response_format={"type": "json_object"},
                temperature=0,
                max_tokens=500,
            )
            result = json.loads(response.choices[0].message.content)
            matches = result.get("results", [])
        except (json.JSONDecodeError, Exception) as e:
            print(f"  [CustomDetector] Warning: API error — {e}. Skipping custom rules.")
            return []

        alerts = []
        for match in matches:
            if not match.get("matched", False):
                continue

            rule_idx = match.get("rule_index", 0)
            if rule_idx < 0 or rule_idx >= len(rules):
                continue

            confidence = min(1.0, max(0.0, float(match.get("confidence", 0.5))))
            alerts.append({
                "rule":        f"custom_rule_{rule_idx}",
                "severity":    "warning",
                "timestamp":   frame.get("timestamp", ""),
                "location":    frame.get("location", ""),
                "description": f"Custom rule matched: '{rules[rule_idx]}' — {match.get('reason', '')}",
                "confidence":  confidence,
            })

        return alerts
