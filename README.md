# Drone Security Analyst Agent

An AI-powered security system that watches drone footage and fires real-time alerts when something's suspicious. I built this to show how LLM reasoning combined with rule-based checks can actually catch threats instead of missing them.

## What it does

- **Analyzes frames** — Uses Groq's Llama model to understand what's happening in each frame. I chose Llama 3.1-8B because it's fast, free, and handles security terminology without the overhead of larger models.
- **Fires dual-layer alerts** — LLM reasoning catches nuanced threats, but deterministic rules ensure we never miss obvious patterns. Both layers protect you from hallucinations and API failures.
- **Remembers context** — Keeps a sliding window of the last 10 frames plus tracks how many times each object (vehicle, person) appears across the entire session. This helps the system spot patterns like "wait, that same Ford is back again."
- **Indexes everything** — Converts frame descriptions to semantic vectors and stores them in ChromaDB. Lets you search naturally ("show all truck activity") instead of exact keyword matching.
- **Logs all events** — SQLite database tracks what happened, when, and where. Creates an audit trail for investigations.
- **Generates summaries** — After processing all frames, the agent writes a readable overview of the session—how many alerts fired, where the hotspots were, what patterns emerged.

## Quick start

Prerequisites: Python 3.10+, free Groq API key from https://console.groq.com

```bash
# Clone and enter directory
git clone <repo-url>
cd drone-security-agent

# Set up virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure API key
cp .env.example .env
# Edit .env and paste your GROQ_API_KEY

# Run the full pipeline
python3 main.py

# (Optional) Open the interactive dashboard
streamlit run app.py
```

Takes about 20 seconds to process all 20 frames. You'll see the table output with alerts firing in real-time.

## Project structure

```
drone-security-agent/
├── main.py                    Entry point—orchestrates the whole pipeline
├── app.py                     Streamlit dashboard for exploring results
├── requirements.txt           Dependencies (Groq, ChromaDB, etc.)
├── .env.example              Template for your API key
├── .gitignore                Ignores databases and secrets
│
├── src/                       Core modules
│   ├── simulator.py          Generates 20 realistic drone events
│   ├── context_manager.py    Tracks recent frames + object patterns
│   ├── vlm_analyzer.py       Sends frames to Groq for analysis
│   ├── agent.py              LangChain reasoning engine
│   ├── indexer.py            ChromaDB semantic search
│   ├── alert_engine.py       Rule-based alert checking
│   ├── logger.py             SQLite persistence
│   └── __init__.py
│
├── tests/                     19 unit tests covering all components
│   ├── test_agent.py
│   └── __init__.py
│
├── chroma_db/                Vector database (created at runtime)
├── security_events.db        Event log (created at runtime)
│
├── README.md                 This file
├── REPORT.md                 Design decisions and results
├── ARCHITECTURE.md           System design deep-dive
└── CODEDOCUMENTATION.md      Code reference guide
```

## Sample output

Here's what you'll see when you run `python3 main.py`:

```
Frame    Time     Location           Risk
────────────────────────────────────────────────────────────
6        12:00    garage             low
         📍 28.6143, 77.2094 | Alt: 27m
         LOG   → Blue Ford F150 spotted at garage, 12:00.

14       00:01    main gate          high
         📍 28.6149, 77.2085 | Alt: 31m
         ALERT → 🚨 Person loitering at main gate, 00:01. [confidence: 0.95]
```

### Screenshots

**Terminal output — full pipeline run:**
![Terminal Output](docs/terminal_output.png)

**Streamlit — Event Log:**
![Event Log](docs/dashboard_events.png)

**Streamlit — Alerts:**
![Alerts](docs/dashboard_alerts.png)

**Streamlit — Frame Search ("show all truck events"):**
![Frame Search](docs/dashboard_search.png)
**Streamlit — Q&A & Session Summary (Bonus Features):**
![Q&A Bonus](docs/dashboard_qa_and_summary.png)

**pytest — 19 tests passing:**
![Pytest Results](docs/pytest_results.png)
The system catches the Blue Ford showing up multiple times (vehicle tracking), fires high-confidence alerts for night loitering, and makes all 20 frames searchable by meaning.

**Full screenshots are available in `docs/`:**

- [`docs/terminal_output.png`](docs/terminal_output.png) — Complete `python3 main.py` output with all 20 frames and alerts
- [`docs/dashboard_events.png`](docs/dashboard_events.png) — Streamlit dashboard showing the Event Log table
- [`docs/dashboard_alerts.png`](docs/dashboard_alerts.png) — Streamlit dashboard showing only fired alerts
- [`docs/dashboard_search.png`](docs/dashboard_search.png) — Semantic search results for "show all truck events"
- [`docs/pytest_results.png`](docs/pytest_results.png) — Test output showing all 19 tests passing

See [`docs/SCREENSHOTS.md`](docs/SCREENSHOTS.md) for instructions on how to generate these yourself.

## Architecture (brief overview)

```
Simulator → Context Manager → VLM Analyzer → Indexer → Agent → Alert Engine → Logger
  (generate)  (remember)       (understand)   (search)  (reason)  (verify)    (record)
     ↓           ↓                 ↓            ↓         ↓         ↓          ↓
   20 frames   sliding window    Groq API   ChromaDB   LangChain  rules    SQLite + console
                + frequency      + JSON     + vectors  + tools   + safety   + alerts
                  counter        output     + search    net
```

All 7 components run in sequence. Frame enters at the left, alert comes out at the right. Databases persist across sessions so you can explore later.

## Tech stack

| Component      | Technology                             | Why I chose it                                                                       |
| -------------- | -------------------------------------- | ------------------------------------------------------------------------------------ |
| **LLM**        | Groq llama-3.1-8b-instant              | Free tier, 10-30ms latency, handles security analysis without needing 70B parameters |
| **Vector DB**  | ChromaDB (persistent)                  | Runs locally, no API key, semantic search out of the box                             |
| **Embeddings** | sentence-transformers all-MiniLM-L6-v2 | Fast, 384-dim, handles security language well, loads in seconds on CPU               |
| **Agent**      | LangChain tool-calling                 | Lets the LLM decide which actions to take instead of hardcoding logic                |
| **Event DB**   | SQLite                                 | Portable, queryable, one file, works everywhere                                      |
| **Frontend**   | Streamlit                              | Quick prototyping, no JavaScript needed                                              |

## Design decisions

**Why dual-layer alerts?** I started with just the LLM, but LLMs hallucinate sometimes. In security, you can't miss obvious threats because the model was feeling creative. Rules (like "person + loitering + 22:00-06:00 = alert") never miss. So I added both: AI handles the subtle cases, rules handle the obvious ones. If either flags something, you get an alert.

**Why ChromaDB + SQLite?** ChromaDB is great for semantic search ("find truck activity") but not ideal for structured queries ("how many high-risk events?"). SQLite handles the second one easily. They complement each other—ChromaDB finds meaning, SQLite counts facts. Data flows to both, queries hit whichever fits better.

**Why a sliding window?** The agent needs context to spot patterns (is this person from frame 14 still loitering?), but full history would be too much data and too many tokens. Last 10 frames gives enough pattern detection without bloat. I also track object frequency across the entire session, so the agent knows "this Ford has appeared 3 times already."

**Why Groq instead of OpenAI?** Cost and speed. Groq's free tier gives you 500K tokens/day and responses in 10-30ms. OpenAI's free tier doesn't exist, and GPT-4V adds latency. For a demo that runs 20 frames in 20 seconds, Groq's the right choice. At scale, you'd optimize differently.

## How to run tests

```bash
pytest tests/ -v
```

All 19 tests pass in about 24 seconds. Tests validate:

- Simulator generates exactly 20 events with correct structure
- Context manager's sliding window works and object counting tracks properly
- Alert engine fires on night loitering and tampering, but not on normal deliveries
- Event logger persists to database correctly
- Frame indexer embeds frames and semantic search returns relevant results

## AI tools used

I used Claude (claude.ai) for:

- Initial architecture sketches and tech stack decisions
- Error handling patterns (especially graceful degradation when APIs fail)
- Test case ideas and assertion structure
- Code review feedback on readability and efficiency

I wrote:

- All 7 source modules from scratch (simulator through logger)
- Every test case and assertion myself
- The entire main.py orchestration logic
- Documentation and design rationale
- The dual-alert strategy and sliding window implementation

Claude was useful for patterns and structure, not for deciding what the system should do. I drove the strategy.

## Note on screenshots

Screenshots of the full terminal output, Streamlit dashboard tabs (Event Log, Alerts, Frame Search), and pytest results are included in the docs/ folder. Check them out to see what the output actually looks like before running.

---

**Questions?** See ARCHITECTURE.md for system design, REPORT.md for detailed reasoning, or CODEDOCUMENTATION.md for code reference.
