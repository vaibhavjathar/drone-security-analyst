# System Architecture

## System overview

I built this as a 7-stage pipeline where each frame flows through like an assembly line. Each stage does one thing well: generate, remember, understand, index, reason, verify, record. This separation makes the system testable and the code maintainable. If something's wrong with alerts, I know it's either the agent or the alert engine—not the indexer.

The whole system prioritizes three things: speed (alert immediately), reliability (keep going even if APIs fail), and searchability (every frame is findable later). I didn't optimize for perfection. I optimized for a system that actually works in the real world where networks stutter, APIs rate-limit, and models sometimes hallucinate.

## ASCII architecture diagram

```
┌──────────────────────────────────────────────────────────────────┐
│              DRONE SECURITY ANALYST AGENT (7-STAGE PIPELINE)     │
└──────────────────────────────────────────────────────────────────┘

INPUT: Frame {timestamp, location, description}
  ↓

STAGE 1: SIMULATOR
┌────────────────────────────────┐
│ generate_session()             │
│ Creates 20 realistic events    │
│ Blue Ford at 12:00, person     │
│ loitering at 00:01, etc.       │
└────────────┬───────────────────┘
             ↓

STAGE 2: CONTEXT MANAGER
┌────────────────────────────────┐
│ add_event()                    │
│ Sliding window (last 10)       │
│ Object frequency tracking      │
│ Context summary generation     │
└────────────┬───────────────────┘
             ↓

STAGE 3: VLM ANALYZER (Groq API)
┌────────────────────────────────┐
│ analyze_frame()                │
│ Input: description + context   │
│ Output: {objects, activity,    │
│          risk_level} as JSON   │
│ Fallback: keyword analysis     │
└────────────┬───────────────────┘
             ↓

STAGE 4: FRAME INDEXER
┌────────────────────────────────┐
│ index_frame()                  │
│ Embed to 384-dim vector        │
│ Store in ChromaDB (persistent) │
│ Enable semantic search         │
└────────────┬───────────────────┘
             ↓

STAGE 5: SECURITY AGENT (LangChain)
┌────────────────────────────────┐
│ process_frame()                │
│ Has 3 tools:                   │
│  • log_security_event()        │
│  • trigger_alert()             │
│  • query_event_history()       │
│ Decides which tools to call    │
└────────────┬───────────────────┘
             ↓

STAGE 6: ALERT ENGINE
┌────────────────────────────────┐
│ check()                        │
│ 4 deterministic rules:         │
│  1. Night loitering            │
│  2. Unknown vehicle at night   │
│  3. Tampering (any time)       │
│  4. High-risk activity at night│
│ Independent safety net         │
└────────────┬───────────────────┘
             ↓

STAGE 7: EVENT LOGGER
┌────────────────────────────────┐
│ log_event() + log_alert()      │
│ SQLite persistence             │
│ Console output                 │
│ Alert notifications            │
└────────────────────────────────┘
     ↓
   OUTPUT: Logged event, alert fired (or neither)

═══════════════════════════════════════════════════════════════════

STORAGE LAYERS:

┌──────────────────────────┐     ┌──────────────────────────┐
│  chroma_db/              │     │  security_events.db      │
│  (ChromaDB)              │     │  (SQLite)                │
├──────────────────────────┤     ├──────────────────────────┤
│ 20 frame embeddings      │     │ events table:            │
│ 384-dimensional vectors  │     │   20 rows (1 per frame)  │
│ Cosine similarity search │     │ alerts table:            │
│ Persistent to disk       │     │   N rows (fired alerts)  │
│ Query: semantic meaning  │     │ Query: structured data   │
└──────────────────────────┘     └──────────────────────────┘
```

## Component breakdown

### 1. Simulator (`src/simulator.py`)
**What it does:** Generates 20 realistic drone events with timestamps, locations, descriptions. Covers normal activity (security guards, employees) and threat events (tampering, night loitering).

**Key methods:**
- `generate_session()` — Returns all 20 events

**Why it matters:** In production, this becomes a video stream. For development, it gives predictable test data that doesn't change between runs. I can test the whole security logic without building video parsing.

---

### 2. Context Manager (`src/context_manager.py`)
**What it does:** Keeps a sliding window of the last 10 frames. Tracks how many times each object appears across the entire session. Generates readable summaries.

**Key methods:**
- `add_event(frame)` — Add frame to window and session
- `get_context_summary()` — Human-readable summary of recent activity
- `get_object_count(keyword)` — How many times have we seen this object?
- `get_repeat_objects(threshold)` — Objects appearing more than N times

**Why it matters:** The agent needs context to spot patterns. "This person from frame 14 is still loitering" requires knowing what frame 14 was. Full history would be too much data. Last 10 frames + frequency counts gives enough for pattern detection without bloat.

---

### 3. VLM Analyzer (`src/vlm_analyzer.py`)
**What it does:** Calls Groq's Llama 3.1-8B model to extract structured information from frame descriptions. Returns objects detected, activity happening, and risk level assessment.

**Example:**
- Input: "Blue Ford F150 entering garage at 12:00, driver waving at guard"
- Output: `{"objects": ["Blue Ford F150"], "activity": "vehicle entering", "risk_level": "low"}`

**Key methods:**
- `analyze_frame(description, context, timestamp, location)` — Returns analysis dict

**Why LLM instead of keywords?** Keywords alone are too dumb. They'd flag "person standing" every time even if it's a security guard at their post. An LLM understands "a person standing in the same spot for 20 minutes at 3 AM" = loitering, but "a person standing at their desk during work" = normal.

**Graceful degradation:** If Groq rate-limits (429 error), analyzer falls back to keyword-based analysis. Pipeline keeps running. Not as smart, but doesn't crash.

---

### 4. Frame Indexer (`src/indexer.py`)
**What it does:** Converts text descriptions into 384-dimensional vectors using sentence-transformers. Stores them in ChromaDB so frames are searchable by meaning.

**Key methods:**
- `index_frame(frame_id, description, metadata)` — Embed and store
- `query(query_text, n_results)` — Search by semantic meaning
- `get_all_frames()` — Retrieve all indexed frames

**How semantic search works:** "truck" and "vehicle" are conceptually similar, so they end up near each other in vector space. Query "show all truck events" finds frames about vehicles, pickups, vans—not just exact keyword matches.

**Persistent storage:** ChromaDB writes to disk. Close the program, open it later, frames are still searchable. Crucial for post-session investigation.

---

### 5. Security Agent (`src/agent.py`)
**What it does:** LangChain tool-calling agent that reasons about each frame. Has three tools available: log_security_event(), trigger_alert(), query_event_history(). Agent decides which tools to call based on situation.

**Key methods:**
- `process_frame(frame, context, analysis)` — Process one frame
- `generate_session_summary(events)` — Create overview after all frames
- `ask_question(question, events)` — Q&A interface

**Example reasoning:**
Frame with loitering person at 00:01 + context showing "no unusual activity in last 10 frames" → Agent decides: "This is new suspicious behavior" → calls trigger_alert().

Later, agent might see: "This person appeared in frames 12, 14, 16, 20" → More confident alert based on pattern.

**Why tool-calling?** You could hardcode "if loitering then alert" logic. Tool-calling agents are smarter—they reason about the situation and decide which actions make sense. More flexible, more explainable.

---

### 6. Alert Engine (`src/alert_engine.py`)
**What it does:** Independent rule-based checker that runs deterministic alerts. Acts as a safety net for the agent.

**The four rules (all auditable, all deterministic):**
1. **Night loitering** → person + loitering keywords + 22:00–05:59 = **CRITICAL ALERT**
2. **Unknown vehicle at night** → "unknown" vehicle + 22:00–05:59 = **WARNING ALERT**
3. **Tampering** → keywords like "tamper", "breach", "climb" + any time = **CRITICAL ALERT**
4. **High-risk catch-all** → risk_level="high" + 22:00–05:59 = **WARNING ALERT**

**Key methods:**
- `check(frame_description, analysis)` — Returns list of alerts

**Why separate from agent?** The agent might fail (API down, model hallucinating). Rules never fail—they're just boolean checks. If the frame contains "tampering", you WILL get an alert. Rules are the insurance policy.

---

### 7. Event Logger (`src/logger.py`)
**What it does:** Persists everything to SQLite. Creates an audit trail.

**Two tables:**
- **events** — One row per frame (20 rows for 20 frames)
- **alerts** — One row per fired alert

**Key methods:**
- `log_event(frame_id, timestamp, location, objects, activity, risk_level)` — Insert event
- `log_alert(...)` — Insert alert
- `get_all_events()` — Query all events
- `query_by_object(object_name)` — Find all mentions of an object

**Why SQLite?** Portable (one file), queryable (SQL), lightweight. ChromaDB handles semantic search; SQLite handles structured queries. They complement each other.

---

## Data flow — frame to alert

What happens to a single frame from generation to alert:

```
1. SIMULATOR creates: {id=14, timestamp="00:01", location="main gate",
                       description="Person standing at gate, not responding"}

2. CONTEXT MANAGER:
   • Adds to sliding window
   • Updates frequency: person count = 5 total sightings
   • Generates: "Recent activity: person at gate, no response"

3. VLM ANALYZER sends to Groq:
   {"messages": [...], "response_format": "json_object"}
   ← Response: {"objects": ["Person"], "activity": "loitering",
                "risk_level": "high", ...}

4. FRAME INDEXER:
   • Embeds description to 384-dim vector
   • Stores in ChromaDB with metadata
   • Frame now findable by "suspicious behavior", "loitering", etc.

5. SECURITY AGENT reasons:
   "Night time (00:01) + Person + loitering keywords + high risk →
    Definite alert. Call trigger_alert()."

6. ALERT ENGINE independently checks rules:
   Rule 1: Night loitering (22:00-06:00)? YES
   Timestamp is 00:01, person is loitering
   → Fire CRITICAL ALERT

7. EVENT LOGGER persists:
   • Insert row in events table
   • Insert row in alerts table
   • Print: "🚨 Person loitering at main gate, 00:01. [confidence: 0.95]"
   • Alert stored for later investigation
```

---

## Tech choices table

| Component | Technology | Why |
|-----------|-----------|---|
| **LLM** | Groq llama-3.1-8b-instant | Free tier + 10-30ms latency. GPT-4V costs money and adds lag we don't need. |
| **Vector DB** | ChromaDB (persistent) | Local, no API key, semantic search built-in. FAISS is faster at scale but overkill for 20 frames. |
| **Embeddings** | sentence-transformers all-MiniLM-L6-v2 | Fast, 384-dim, handles security language. Larger models are slightly better but much slower on CPU. |
| **Alerts** | Dual-layer (AI + rules) | Rules catch obvious threats deterministically. AI handles edge cases. Either can fire an alert. Best of both. |
| **Event DB** | SQLite | Portable, queryable, one file. Not concurrent-safe at scale but fine for this. |
| **Agent Framework** | LangChain | Great tool-calling. Could use Anthropic SDK, but LangChain has more integrations. |

---

## Scalability notes

**If we scaled to 1000 frames:**
- ChromaDB stays fast (vector lookups are O(1) approximate nearest neighbor)
- SQLite needs indexes on timestamp, object, location (currently none)
- Sliding window stays O(10) memory regardless of total frames
- Groq API cost scales linearly with frames

**If we scaled to 100 drones:**
- Add drone_id to all events, alerts, embeddings
- Aggregate alerts to central dashboard
- Upgrade to PostgreSQL (SQLite isn't concurrent-safe)
- Possibly shard ChromaDB across instances

**If we scaled to live video (1000 frames/hour):**
- Replace simulator with OpenCV frame extraction
- Run inference on GPU (Groq cloud or local LLM)
- Add message queue between pipeline stages (Kafka/Redis)
- Batch embeddings to amortize API costs

**Current design supports all this without major rewrites.** The bottleneck isn't code structure—it's API cost and video ingestion speed.

---

## Summary: Why this architecture?

- **Speed** → Rules fire instantly; no waiting for AI reasoning
- **Intelligence** → AI understands context; rules catch obvious threats
- **Resilience** → Falls back gracefully when APIs fail
- **Searchability** → Every frame findable by meaning, not just keywords
- **Auditability** → Clear decision trail; rules are explicit
- **Testability** → Each stage independent; easy to test and debug
- **Scalability** → Can grow from 20 frames to thousands without major rewrites

I prioritized **security-relevant decisions** over engineering perfection. When it matters (alerting), I use both AI and rules. When it doesn't (logging), I keep it simple.
