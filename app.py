"""
The interactive dashboard. Run main.py first to collect data, then open this 
to browse events, search frames by meaning, see alerts, and ask questions. 
Think of it as the "human interface" to the security system.
"""

import sys
import os

import streamlit as st

from dotenv import load_dotenv
load_dotenv()

# streamlit config (must be first)
st.set_page_config(
    page_title="Drone Security Agent",
    page_icon="🚁",
    layout="wide",
)

# project imports────
try:
    from src.logger  import EventLogger
    from src.indexer import FrameIndexer
    from src.agent   import SecurityAgent
    from src.context_manager import ContextManager
except ImportError as e:
    st.error(f"Import error: {e}. Make sure you run `streamlit run app.py` from the project root.")
    st.stop()


# ──────────────────────────────────────────────────────────────────────────────
# Cached resources — only loaded once per session
# ──────────────────────────────────────────────────────────────────────────────

@st.cache_resource
def get_logger():
    return EventLogger(db_path="security_events.db")

@st.cache_resource
def get_indexer():
    return FrameIndexer(persist_dir="./chroma_db")

@st.cache_resource
def get_agent():
    logger  = get_logger()
    indexer = get_indexer()
    ctx     = ContextManager(window_size=10)
    return SecurityAgent(logger, indexer, ctx)


def data_ready() -> bool:
    """Did we already run the pipeline? Check if the data exists."""
    if not os.path.exists("security_events.db"):
        return False
    try:
        if get_logger().get_event_count() == 0:
            return False
        # and the search index is populated
        if get_indexer().count() == 0:
            return False
        return True
    except Exception:
        return False


# ──────────────────────────────────────────────────────────────────────────────
# UI
# ──────────────────────────────────────────────────────────────────────────────

st.title("🚁 Drone Security Analyst Agent")
st.caption("FlytBase AI Engineer Assignment — Live Dashboard")

if not data_ready():
    st.warning(
        "No session data found. Run the pipeline first:\n\n"
        "```bash\npython main.py\n```"
    )
    st.stop()

logger  = get_logger()
indexer = get_indexer()
agent   = get_agent()

# stats at the top
col1, col2, col3, col4 = st.columns(4)
all_events = logger.get_all_events()
all_alerts = logger.get_all_alerts()
high_risk  = [e for e in all_events if e.get("risk_level") == "high"]

col1.metric("Frames Processed", len(all_events))
col2.metric("Alerts Triggered", len(all_alerts))
col3.metric("High-Risk Events", len(high_risk))

# try to get the index count — might fail
try:
    frames_indexed = indexer.count()
except Exception:
    frames_indexed = 0
col4.metric("Frames Indexed", frames_indexed)

st.divider()

# four tabs for different views
tab1, tab2, tab3, tab4 = st.tabs(
    ["📋 Event Log", "🚨 Alerts", "🔍 Frame Search", "💬 Q&A"]
)

# tab 1: all events
with tab1:
    st.subheader("All logged events")

    risk_filter = st.selectbox(
        "Filter by risk level",
        ["All", "low", "medium", "high"],
        index=0,
    )

    rows = all_events
    if risk_filter != "All":
        rows = [e for e in all_events if e.get("risk_level") == risk_filter]

    if rows:
        import pandas as pd
        df = pd.DataFrame(rows)[
            ["frame_id", "timestamp", "location", "objects", "activity", "risk_level"]
        ]
        df.columns = ["Frame", "Time", "Location", "Objects", "Activity", "Risk"]
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No events match the selected filter.")

# tab 2: just the alerts
with tab2:
    st.subheader("Security alerts fired this session")

    if all_alerts:
        for alert in all_alerts:
            severity = alert.get("severity", "warning")
            icon     = "🚨" if severity == "critical" else "⚠️"
            with st.container(border=True):
                st.markdown(
                    f"{icon} **[{alert['timestamp']}] {alert['location'].upper()}**  \n"
                    f"{alert['description']}  \n"
                    f"Severity: `{severity}`"
                )
    else:
        st.success("No alerts recorded in this session.")

# tab 3: search frames
with tab3:
    st.subheader("Semantic frame search")
    st.caption("Search indexed frames by object, activity, or description.")

    query = st.text_input(
        "Search query",
        placeholder='e.g. "show all truck events", "loitering at night"',
    )

    if query:
        results = indexer.query(query, n_results=5)
        formatted = indexer.format_results(results)
        st.code(formatted, language=None)

# tab 4: ask questions
with tab4:
    st.subheader("Ask a question about this session")
    st.caption("Powered by Groq llama-3.3-70b-versatile · Bonus Feature")

    question = st.text_input(
        "Your question",
        placeholder='e.g. "What objects were seen at the main gate?"',
    )

    if question:
        with st.spinner("Thinking..."):
            answer = agent.ask_question(question, all_events)
        st.success(answer)

    st.divider()
    st.subheader("Session summary")
    if st.button("Generate one-sentence summary"):
        with st.spinner("Summarising session..."):
            summary = agent.generate_session_summary(all_events)
        st.info(summary)
