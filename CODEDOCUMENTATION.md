# Code Documentation: Drone Security Analyst Agent

## Setup and installation

**Requirements:** Python 3.10 or later, pip, virtual environment

**Step 1: Get your Groq API key**
1. Go to https://console.groq.com
2. Sign up (free)
3. Get your API key from the dashboard
4. Keep it handy—you'll need it in 5 minutes

**Step 2: Create virtual environment**
```bash
cd drone-security-agent
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
```

**Step 3: Install dependencies**
```bash
pip install -r requirements.txt
```

**Step 4: Configure environment**
```bash
cp .env.example .env
```

Now open `.env` with your text editor and paste your Groq API key:
```
GROQ_API_KEY=your-actual-key-here
```

Save the file. You're done.

---

## Running the project

**Process all 20 frames end-to-end:**
```bash
python3 main.py
```

Takes about 20 seconds. Outputs a table with frames, locations, risk levels, and alerts. Databases get created automatically (chroma_db/, security_events.db).

**Open the interactive dashboard:**
```bash
streamlit run app.py
```

Browser opens to http://localhost:8501 with three tabs: Event Log, Alerts, Frame Search.

**Run the test suite:**
```bash
pytest tests/ -v
```

All 19 tests pass in about 24 seconds. Validates each component independently.

---

## Module reference

### src/simulator.py
**Purpose:** Generates 20 realistic drone security events.

**Key function:**
```python
generate_session() -> List[Dict]
```
Returns a list of 20 dicts, each with: `id`, `timestamp`, `location`, `description`.

Covers:
- Normal activity (guards, employees, deliveries)
- Suspicious activity (tampering, loitering, unknown vehicles)
- Full day cycle (06:00 through 04:30 next morning)

**What I did:** Hand-wrote 20 realistic scenarios with Blue Ford vehicle tracking, night loitering, and perimeter checks. These test the whole pipeline end-to-end.

---

### src/context_manager.py
**Purpose:** Maintains sliding window of recent frames + object frequency tracking.

**Key methods:**
```python
add_event(event: Dict) -> None
```
Adds frame to the sliding window and session history. Updates object frequency counts.

```python
get_context_summary() -> str
```
Returns human-readable summary: "Recent activity: person at gate, Blue Ford spotted 3x this session..."

```python
get_object_count(keyword: str) -> int
```
Case-insensitive count of how many times an object appeared.

```python
get_repeat_objects(threshold: int = 2) -> Dict[str, int]
```
Returns all objects that appeared >= threshold times (useful for pattern flagging).

**Configuration:**
- Default window size: 10 frames (in `__init__`)
- Change this to keep more/less history

**What I did:** Built the sliding window to balance pattern detection (need some history) with data bloat (can't keep everything).

---

### src/vlm_analyzer.py
**Purpose:** Calls Groq LLM to extract structured information from frame descriptions.

**Key function:**
```python
analyze_frame(
    frame_description: str,
    context_summary: str,
    timestamp: str = "",
    location: str = ""
) -> Dict[str, Any]
```
Sends description + context to Groq, gets back structured JSON with `objects`, `activity`, `risk_level`, etc.

**Fallback:** If Groq is rate-limited (429), falls back to `_fallback()` which does keyword-based analysis.

**Configuration:**
- Model: `llama-3.1-8b-instant` (in line 78)
- Max tokens: 400 (line 85)
- Temperature: 0 (deterministic, line 84)

Change the model if Groq releases a better free model. Change max_tokens if you get truncated responses.

**What I did:** Wrapped the API call with try/except to handle rate limits gracefully. Fallback analysis keeps the pipeline running even if the API hiccups.

---

### src/indexer.py
**Purpose:** Embeds frame descriptions and stores them in ChromaDB for semantic search.

**Key methods:**
```python
index_frame(
    frame_id: str,
    description: str,
    metadata: Dict
) -> None
```
Converts description to 384-dim vector and stores in ChromaDB with metadata.

```python
query(query_text: str, n_results: int = 5) -> List[Dict]
```
Semantic search—finds frames similar in meaning to your query.

```python
get_all_frames() -> List[Dict]
```
Retrieves all indexed frames (useful for dashboard).

**Configuration:**
- Persist directory: `chroma_db/` (line 19)
- Change this to store vectors elsewhere

**What I did:** Used sentence-transformers for embeddings (fast, 384-dim) and ChromaDB persistence (data survives between runs).

---

### src/alert_engine.py
**Purpose:** Deterministic rule-based safety net for catching obvious threats.

**Key method:**
```python
check(
    frame_description: str,
    analysis: Dict
) -> List[Dict]
```
Returns list of alerts that fired (empty list if no rules matched).

**The four rules:**
1. Night loitering: person + loitering keywords + 22:00–05:59 → CRITICAL
2. Unknown vehicle night: "unknown" + vehicle + 22:00–05:59 → WARNING
3. Tampering: "tamper"/"breach"/"climb" any time → CRITICAL
4. High-risk night: risk_level="high" + 22:00–05:59 → WARNING

**Configuration:**
All hardcoded in the function (lines 12-43). Change keywords, times, or severities here.

**What I did:** Kept rules simple and auditable—boolean checks, no magic. They're meant to be a safety net, not the main alert system.

---

### src/logger.py
**Purpose:** SQLite persistence—audit trail of all events and alerts.

**Key methods:**
```python
log_event(
    frame_id: str,
    timestamp: str,
    location: str,
    objects: List[str],
    activity: str,
    risk_level: str
) -> None
```
Inserts row in `events` table.

```python
log_alert(frame_id: str, severity: str, message: str) -> None
```
Inserts row in `alerts` table.

```python
get_all_events() -> List[Dict]
```
Retrieves all events (used by dashboard and Q&A).

```python
query_by_object(object_name: str) -> List[Dict]
```
Find all events mentioning a specific object.

**Database file:** `security_events.db` (created automatically)

**What I did:** Simple SQLite schema (2 tables, no complex joins). Queryable by timestamp, object, location for post-session investigation.

---

### src/agent.py
**Purpose:** LangChain tool-calling agent that reasons about frames and decides what actions to take.

**Key methods:**
```python
process_frame(
    frame: Dict,
    context_summary: str,
    analysis: Dict
) -> Dict
```
Processes one frame. Agent decides whether to log/alert/query history.

```python
generate_session_summary(events: List[Dict]) -> str
```
Creates natural-language overview after all frames processed.

```python
ask_question(question: str, events: List[Dict]) -> str
```
Q&A interface—user asks about the session, agent answers using the event data.

**Tools available to agent:**
- `log_security_event()` — Record this event
- `trigger_alert()` — Sound the alarm
- `query_event_history()` — Look up past events

Agent calls whichever tools make sense for the situation.

**Configuration:**
- Model: `llama-3.1-8b-instant` (line 103)
- Temperature: 0.3 (line 104)

**What I did:** Built tool-calling agent with defined tools instead of hardcoding if/then logic. More flexible, more explainable.

---

### src/__init__.py
Empty file (Python package marker).

---

## Configuration

**Customizable settings:**

| Setting | File | Location | Notes |
|---------|------|----------|-------|
| Window size | context_manager.py | line 15 | How many frames to remember (default 10) |
| Number of frames | simulator.py | line 34 | How many events to generate (default 20) |
| Alert rules | alert_engine.py | lines 12–43 | Customize keywords, times, severities |
| ChromaDB location | indexer.py | line 19 | Where to store vectors (default `chroma_db/`) |
| Model | vlm_analyzer.py, agent.py | lines 78, 103 | Switch to newer model if Groq releases one |
| API key | .env | N/A | Your Groq API key |

---

## Test coverage

All 19 tests validate core functionality:

**Simulator (3 tests)**
- ✓ `test_simulator_generates_events` — Generates exactly 20 events
- ✓ `test_event_has_required_fields` — Each event has id, timestamp, location, description
- ✓ `test_events_span_full_day` — Events cover 06:00 through 04:30

**Context Manager (3 tests)**
- ✓ `test_window_size_limit` — Sliding window enforces max 10 frames
- ✓ `test_object_frequency_tracking` — Tracks how many times each object appears
- ✓ `test_context_summary_generation` — Summary is readable and includes recent activity

**VLM Analyzer (2 tests)**
- ✓ `test_analyze_frame_returns_json_structure` — Output has required fields
- ✓ `test_fallback_analysis_on_api_failure` — Falls back gracefully when API fails

**Alert Engine (3 tests)**
- ✓ `test_night_loitering_triggers_critical` — Person loitering 22:00–06:00 = alert
- ✓ `test_tampering_triggers_alert` — Tampering keywords always trigger alert
- ✓ `test_normal_delivery_no_alert` — Daytime delivery doesn't trigger alert

**Event Logger (2 tests)**
- ✓ `test_log_event_persists_to_db` — Events actually get saved
- ✓ `test_query_by_object_returns_correct_events` — Can find events by object name

**Frame Indexer (2 tests)**
- ✓ `test_index_frame_creates_embedding` — Descriptions get converted to vectors
- ✓ `test_semantic_search_returns_relevant_results` — "truck events" query finds vehicles

**Security Agent (1 test)**
- ✓ `test_process_frame_returns_structured_output` — Agent returns complete analysis

**Run tests:**
```bash
pytest tests/ -v                # All tests
pytest tests/ -v --tb=short     # Less verbose output
pytest tests/test_agent.py::TestSimulator::test_simulator_generates_events -v  # One test
pytest tests/ -v --timeout=60   # Increase timeout if tests hang
```

---

## Common issues and fixes

**Issue: "No module named 'dotenv'"**
- Cause: dotenv package not installed
- Fix: Code handles this gracefully—reads .env manually anyway
- No action needed

**Issue: "Groq API Rate Limit (429)"**
- Cause: Sent too many tokens per minute (Groq free tier = 6000 TPM)
- Fix: Wait 2 minutes or upgrade Groq tier
- The pipeline continues with fallback analysis anyway
- If it keeps happening, add `time.sleep(1.5)` between frames in main.py (already in the code)

**Issue: "ChromaDB Rust Panic"**
- Cause: Corrupted chroma_db/ folder or Python version incompatibility
- Fix: `rm -rf chroma_db/ security_events.db` then `python3 main.py`
- Databases recreate automatically

**Issue: "tests hang or timeout"**
- Cause: LLM API is slow or rate-limited
- Fix: `pytest tests/ -v --timeout=60` (increase wait time)
- Or wait for API to recover

**Issue: "Frame not showing up in Streamlit dashboard"**
- Cause: Frame wasn't indexed yet (indexer runs during main.py)
- Fix: Make sure main.py completed successfully (look for final summary)
- Restart app.py if you just ran main.py

**Issue: "Database locked"**
- Cause: Another process has database open
- Fix: Kill other Python processes, restart
- SQLite doesn't handle concurrent writes well

---

## Example: Adding a new alert rule

Let's say you want to alert on "deliveries between 19:00-07:00":

1. Open `src/alert_engine.py`
2. Add to the `check()` function (around line 35):

```python
# Check for night delivery
if any(w in desc_lower for w in ["delivery", "truck"]):
    if 19 <= hour or hour < 7:  # 19:00-06:59
        alerts.append({
            "severity": "WARNING",
            "message": f"Night delivery detected: {frame_desc[:60]}"
        })
```

3. Save and test: `pytest tests/test_agent.py -v`

That's it. New rule fires immediately.

---

## Example: Changing the embedding model

Current: sentence-transformers all-MiniLM-L6-v2 (fast, 384-dim)

If you want larger embeddings (more accurate, slower):

1. Open `src/indexer.py` (around line 25)
2. Change:
```python
# From:
self.embedder = SentenceTransformer('all-MiniLM-L6-v2')

# To:
self.embedder = SentenceTransformer('all-mpnet-base-v2')  # Larger, 768-dim
```

3. Delete chroma_db/ (old embeddings won't be compatible)
4. Run `python3 main.py` to re-index

---

## Summary

- **Setup:** 5 minutes (venv, pip install, .env key)
- **Running:** `python3 main.py` to process frames
- **Dashboard:** `streamlit run app.py` to explore results
- **Testing:** `pytest tests/ -v` to validate everything
- **Code structure:** 7 independent modules, clear interfaces
- **Databases:** ChromaDB (semantic) + SQLite (structured)
- **Customization:** Easy to modify rules, models, thresholds

Built for clarity. Designed to scale. Ready to deploy.
