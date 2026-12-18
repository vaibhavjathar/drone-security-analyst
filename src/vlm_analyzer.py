"""
Sends frame descriptions to Groq and gets back structured analysis — objects, 
activity, risk level, all as JSON. In the real world this would get actual 
images from a vision model, but we're working with text descriptions since 
we don't have a real drone. JSON mode keeps the output clean and parseable.
"""

import json
import os
from typing import Dict, Any

from groq import Groq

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

# Re-use a single client instance across all calls
_client: Groq = None


def _get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq()  # just read the API key from env
    return _client


SYSTEM_PROMPT = """You are an AI security analyst for a drone monitoring an Indian property
(residential compound, farmhouse, warehouse, or gated society). Your job is to assess
each frame for genuine security threats — not to flag normal everyday activity.

Return ONLY valid JSON with these exact fields:
{
  "objects": ["array", "of", "detected", "entities"],
  "activity": "one-sentence activity description focusing on BEHAVIOUR not just presence",
  "risk_level": "low|medium|high",
  "location_context": "where relative to the property boundary (inside, outside, near gate, on road, near fence)",
  "notable_details": "clothing, face covered?, carrying tools/bags?, vehicle plates/color, behaviour pattern"
}

For the objects array: Keep each entry 2-4 words max. Be specific about vehicles
(color + type, e.g. 'White Maruti Van') and people (clothing, e.g. 'Man in hoodie').

CRITICAL — Risk level must reflect ACTUAL THREAT to the property owner:
- low    : normal activity that does NOT need attention — daytime pedestrians on the
           road, deliveries (Amazon/Swiggy/Zomato), stray animals, vendors, neighbours,
           security guard rounds, kids playing, regular traffic, auto-rickshaws
- medium : needs monitoring but not urgent — unidentified person near the property
           boundary, unfamiliar vehicle parked nearby, after-hours movement
- high   : genuine threat requiring immediate action — someone near/climbing the
           boundary wall or fence, gate being tampered, person loitering near entry
           point at night, forced entry attempt, fire/smoke, intruder on property

DO NOT mark as high risk: normal people walking on the road, daytime traffic,
delivery vehicles, stray dogs/cows, rain/weather changes, street vendors.
Only mark high when the property owner would actually want to be notified.
"""


def analyze_frame(
    frame_description: str,
    context_summary: str,
    timestamp: str = "",
    location: str = "",
) -> Dict[str, Any]:
    """Send a frame description to the LLM and get back structured analysis."""
    user_content = f"""Analyze this security frame and return JSON:

Frame description: {frame_description}
Timestamp: {timestamp}
Location: {location}
Recent context: {context_summary}

Return only a valid JSON object."""

    # call the API and hope it works
    try:
        response = _get_client().chat.completions.create(
            model=os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": user_content},
            ],
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=400,
        )
        result = json.loads(response.choices[0].message.content)
        return _normalise(result)
    except json.JSONDecodeError:  # if the LLM gives us garbage JSON
        # Fallback if JSON parsing fails for any reason
        return _fallback(frame_description)
    except Exception as e:  # network error, rate limit, whatever
        print(f"  [VLM] Warning: API error — {e}. Using fallback analysis.")
        return _fallback(frame_description)


def _normalise(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Fill in missing keys with safe defaults."""
    return {
        "objects":          raw.get("objects", []),
        "activity":         raw.get("activity", "Activity detected"),
        "risk_level":       raw.get("risk_level", "low").lower(),
        "location_context": raw.get("location_context", ""),
        "notable_details":  raw.get("notable_details", ""),
    }


def _fallback(description: str) -> Dict[str, Any]:
    """Keyword matching when the API is down. Let the pipeline keep going."""
    desc_lower = description.lower()  # case-insensitive

    objects = []  # scan for known keywords
    for keyword in ["truck", "car", "vehicle", "person", "van", "motorcycle", "guard"]:
        if keyword in desc_lower:
            objects.append(keyword)

    risk = "low"  # default
    if any(w in desc_lower for w in ["loitering", "tamper", "unknown", "dark hoodie",
                                      "suspicious", "climbing", "no badge"]):
        risk = "high"
    elif any(w in desc_lower for w in ["unidentified", "after hours", "no lights"]):
        risk = "medium"

    return {
        "objects":          objects or ["unidentified object"],
        "activity":         description[:80],
        "risk_level":       risk,
        "location_context": "",
        "notable_details":  "",
    }
