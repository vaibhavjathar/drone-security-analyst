# Drone Security Analyst Agent

[Launch the local review dashboard and fleet API without credentials](REVIEW.md)

An AI-powered drone surveillance agent that watches live video footage, understands what it sees, and fires real-time security alerts when a genuine threat is detected. Built for Indian property security — residential compounds, farmhouses, warehouses, and gated societies.

The agent uses a dual-layer detection system: an AI reasoning engine (LangChain + Groq) that understands context and nuance, and a deterministic rule engine with 9 security rules that fires regardless of what the AI decides. If the AI goes down, the rules can still evaluate available descriptions. Review each alert against its source. Both missed detections and false positives are possible.

---

## How It Works

```
Video Feed ──> Frame Extraction ──> Vision AI ──> Threat Analysis ──> Alert / Log
                 (OpenCV)         (Llama 4 Scout)  (Dual-Layer)     (SQLite + Map)
```

1. **Video Input** — The agent takes a video file from the drone camera. OpenCV extracts frames at configurable intervals (e.g., every 3-5 seconds).

2. **Scene Understanding** — Each frame is sent to Llama 4 Scout Vision (on Groq) which describes the scene: people, vehicles, clothing, behaviour, and position relative to the property boundary.

3. **Threat Detection** — Two systems run in parallel:
   - **AI Agent** (LangChain) — reasons about context, spots patterns like "this vehicle was here 20 minutes ago"
   - **Rule Engine** — 9 deterministic rules across 3 severity tiers. No API dependency. Never hallucinates. Rule coverage depends on the input description.

4. **Logging & Visualization** — Every frame is stored in SQLite (structured audit trail) and ChromaDB (semantic search). A Streamlit dashboard shows events, alerts, frame thumbnails, and a geospatial heatmap.

---

## Quick Start

**Prerequisites:** Python 3.10+, free Groq API key from https://console.groq.com

```bash
git clone https://github.com/vaibhavjathar/drone-security-analyst.git
cd drone-security-analyst
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure API key
cp .env.example .env
# Edit .env and add your GROQ_API_KEY
```

## Running the Agent

Place your video file in the `data/` folder, then run:

```bash
# Process video footage
python main.py --mode video --video data/your_video.mp4 --interval 5 --location "main gate" --lat 28.6139 --lon 77.2090

# Open the dashboard
streamlit run app.py
```

### Night Surveillance (triggers security alerts)

```bash
python main.py --mode video --video data/your_video.mp4 --interval 3 --location "main gate" --lat 28.6139 --lon 77.2090 --start-time 23:00
```

### With Custom Detection Rules

Define what to watch for in plain English:

```bash
python main.py --mode video --video data/your_video.mp4 --interval 5 --location "main gate" --lat 28.6139 --lon 77.2090 --rules "person carrying a bag near fence" "vehicle without headlights"
```

### CLI Reference

| Argument | Default | Description |
|---|---|---|
| `--video` | — | Path to video file |
| `--interval` | `5` | Seconds between extracted frames |
| `--location` | `camera` | Location label for the camera zone |
| `--lat` / `--lon` | `0.0` | GPS coordinates for the geospatial map |
| `--start-time` | `00:00` | Surveillance start time (e.g., `23:00` for night shift) |
| `--rules` | — | Custom detection rules in plain English |
| `--rules-file` | — | Text file with one rule per line |

---

## The 9 Security Rules (3 Tiers)

### Tier 1 — CRITICAL (Immediate notification)

| Rule | Trigger |
|---|---|
| **Boundary Breach** | Climbing/cutting fence, wall, or gate — any hour |
| **Forced Entry** | Gate/door/window forced open or tampered |
| **Fire / Smoke** | Fire, flame, smoke, burning detected |
| **Night Intruder** | Person inside property boundary at night (22:00-06:00) |

### Tier 2 — WARNING (Check when convenient)

| Rule | Trigger |
|---|---|
| **Night Loitering** | Person lingering near entry point at night |
| **Suspicious Vehicle** | Vehicle parked near gate at night, lights off |
| **Repeat Vehicle** | Same vehicle seen 3+ times (possible recce) |
| **Night Group** | 3+ people gathered near boundary after 22:00 |
| **Person Running** | Someone running near the property |

### Tier 3 — LOG ONLY (No notification)

Daytime pedestrians, deliveries (Amazon, Swiggy, Zomato), auto-rickshaws, stray animals, street vendors, neighbours, guard rounds, kids playing, normal traffic, weather. The system records everything but stays silent.

---

## Indian Context — Why This Matters

Generic security systems generate constant false alerts in India:

| Activity | Generic System | This Agent |
|---|---|---|
| Stray dog near gate | ALERT | Silent — normal in India |
| Auto-rickshaw parked | ALERT: Unknown vehicle | Silent — routine traffic |
| Swiggy delivery at 11 PM | ALERT: Person at night | Silent — late deliveries expected |
| Street vendor (sabzi wala) | ALERT | Silent — daily routine |
| **Person climbing boundary wall** | ALERT | **CRITICAL** |
| **Gate lock being tampered** | ALERT | **CRITICAL** |
| **Same vehicle circling 3 times** | May miss | **WARNING: Possible recce** |

---

## Dashboard

The Streamlit dashboard provides 5 views:

| Tab | Description |
|---|---|
| **Event Log** | All frames in a filterable table with thumbnails |
| **Alerts** | Fired alerts with severity icons |
| **Frame Search** | Semantic search — "show all truck events" |
| **Q&A** | Ask questions about the session in plain English |
| **Map** | Geospatial heatmap with risk-colored markers and patrol path |

Custom detection rules can be defined in the sidebar.

### Screenshots

**Terminal — Agent processing video frames:**

![Terminal Output](docs/terminal_output.png)

**Dashboard — Event Log with frame thumbnails:**

![Dashboard Events](docs/dashboard_events.png)

**Dashboard — Security Alerts:**

![Dashboard Alerts](docs/dashboard_alerts.png)

**Dashboard — Geospatial Heatmap:**

![Dashboard Map](docs/dashboard_map.png)

**Dashboard — Semantic Frame Search:**

![Frame Search](docs/dashboard_search.png)

**Dashboard — Q&A and Session Summary:**

![Q&A](docs/dashboard_qa.png)

**Tests — 33 passing:**

![Tests](docs/pytest_results.png)

---

## Tech Stack

| Component | Technology | Why |
|---|---|---|
| **Vision AI** | Llama 4 Scout (Groq) | Free, fast, multimodal — describes video frames in security context |
| **Text LLM** | Llama 3.1 8B (Groq) | Free tier, <200ms latency, structured JSON extraction |
| **Agent** | LangChain StructuredTool + Pydantic | Typed tool calling with schema enforcement |
| **Vector DB** | ChromaDB (persistent) | Local semantic search with cosine similarity |
| **Embeddings** | all-MiniLM-L6-v2 | 80MB, runs on CPU at ~5ms per encode |
| **Structured DB** | SQLite | Parameterized queries, audit trail with GPS |
| **Video** | OpenCV | Frame extraction at configurable intervals |
| **Frontend** | Streamlit + Folium | Interactive dashboard with geospatial heatmaps |

## Project Structure

```
drone-security-agent/
├── main.py                     Entry point — pipeline orchestration
├── app.py                      Streamlit dashboard (5 tabs + sidebar)
├── requirements.txt            Dependencies
├── .env.example                Template for Groq API key
│
├── src/
│   ├── video_processor.py      OpenCV frame extraction + Llama 4 Scout Vision
│   ├── simulator.py            20 pre-built test scenarios
│   ├── vlm_analyzer.py         Text frame analysis via Groq (JSON mode)
│   ├── agent.py                LangChain security agent with 3 tools
│   ├── alert_engine.py         9 deterministic rules across 3 tiers
│   ├── custom_detector.py      Natural language custom detection
│   ├── context_manager.py      Sliding window (last 10) + object frequency
│   ├── indexer.py              ChromaDB semantic frame indexing
│   └── logger.py               SQLite persistence (events + alerts + GPS)
│
├── tests/                      33 tests across 4 files
│   ├── test_agent.py
│   ├── test_video_processor.py
│   ├── test_custom_detector.py
│   └── test_logger_gps.py
│
└── data/                       Video files + extracted frames (local only)
```

## Testing

```bash
python -m pytest tests/ -v
# 33 tests, all pass in ~25 seconds
```

The test suite also includes a simulation mode (`python main.py` without arguments) that runs 20 pre-built security scenarios covering every alert rule — from morning guard patrols to midnight boundary breaches. Useful for validating the pipeline without a video file.

## AI Tools Used

Claude Code was used for architecture planning, error handling patterns, code review, and test structure. All strategic decisions — dual-layer alerts, Indian context rules, 3-tier severity system, technology choices — were mine. Claude helped execute efficiently; I drove what the system should do.
