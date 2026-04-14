"""
The interactive dashboard. Run main.py first to collect data, then open this 
to browse events, search frames by meaning, see alerts, and ask questions. 
Think of it as the "human interface" to the security system.
"""

import sys
import os

import streamlit as st
import streamlit.components.v1 as components
import folium
from folium.plugins import HeatMap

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
# count alerts from both the alerts table AND events with is_alert=True
alert_events = [e for e in all_events if e.get("is_alert")]
total_alerts = max(len(all_alerts), len(alert_events))
high_risk  = [e for e in all_events if e.get("risk_level") == "high"]

col1.metric("Frames Processed", len(all_events))
col2.metric("Alerts Triggered", total_alerts)
col3.metric("High-Risk Events", len(high_risk))

# try to get the index count — might fail
try:
    frames_indexed = indexer.count()
except Exception:
    frames_indexed = 0
col4.metric("Frames Indexed", frames_indexed)

# ── Sidebar: Custom Detection Rules ──────────────────────────────────────────
st.sidebar.header("Custom Detection Rules")
st.sidebar.caption("Define rules in plain English. They apply to future pipeline runs.")

if "custom_rules" not in st.session_state:
    st.session_state.custom_rules = []

new_rule = st.sidebar.text_input(
    "Add a detection rule",
    placeholder='e.g. "person carrying a bag at night"',
    key="new_rule_input",
)
if st.sidebar.button("Add Rule") and new_rule.strip():
    st.session_state.custom_rules.append(new_rule.strip())

if st.session_state.custom_rules:
    st.sidebar.subheader("Active Rules")
    for i, rule in enumerate(st.session_state.custom_rules):
        col_rule, col_del = st.sidebar.columns([4, 1])
        col_rule.text(f"{i+1}. {rule}")
        if col_del.button("✕", key=f"del_rule_{i}"):
            st.session_state.custom_rules.pop(i)
            st.rerun()

    if st.sidebar.button("Save rules to rules.txt"):
        with open("rules.txt", "w") as f:
            for rule in st.session_state.custom_rules:
                f.write(rule + "\n")
        st.sidebar.success("Saved to rules.txt — use with: python main.py --rules-file rules.txt")

st.divider()

# four tabs for different views
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["📋 Event Log", "🚨 Alerts", "🔍 Frame Search", "💬 Q&A", "🗺️ Map"]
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

        # show frame thumbnails if they exist (video mode)
        thumb_dir = os.path.join("data", "frames")
        if os.path.isdir(thumb_dir):
            st.divider()
            st.subheader("Frame Thumbnails")
            cols = st.columns(4)
            for i, row in enumerate(rows):
                fid = row.get("frame_id", 0)
                thumb_path = os.path.join(thumb_dir, f"frame_{fid:03d}.jpg")
                if os.path.isfile(thumb_path):
                    with cols[i % 4]:
                        st.image(thumb_path, caption=f"Frame {fid} — {row.get('timestamp', '')}", use_container_width=True)
    else:
        st.info("No events match the selected filter.")

# tab 2: just the alerts
with tab2:
    st.subheader("Security alerts fired this session")

    # show alerts from both sources: alerts table + events with is_alert=True
    shown_alerts = []
    for alert in all_alerts:
        shown_alerts.append({
            "timestamp": alert.get("timestamp", ""),
            "location":  alert.get("location", ""),
            "description": alert.get("description", ""),
            "severity": alert.get("severity", "warning"),
        })
    for event in alert_events:
        if event.get("alert_message"):
            shown_alerts.append({
                "timestamp": event.get("timestamp", ""),
                "location":  event.get("location", ""),
                "description": event.get("alert_message", ""),
                "severity": "critical" if event.get("risk_level") == "high" else "warning",
            })

    if shown_alerts:
        for alert in shown_alerts:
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

# tab 5: geospatial heatmap
with tab5:
    st.subheader("Geospatial Event Map")

    # filter events that have GPS data
    geo_events = [
        e for e in all_events
        if e.get("latitude") is not None and e.get("longitude") is not None
        and e.get("latitude") != 0.0
    ]

    if not geo_events:
        st.info(
            "No GPS data available. Re-run the pipeline to populate GPS coordinates:\n\n"
            "```bash\npython main.py\n```"
        )
    else:
        avg_lat = sum(e["latitude"] for e in geo_events) / len(geo_events)
        avg_lon = sum(e["longitude"] for e in geo_events) / len(geo_events)

        m = folium.Map(location=[avg_lat, avg_lon], zoom_start=17)

        risk_colors = {"low": "green", "medium": "orange", "high": "red"}

        # drone patrol path as a dashed polyline
        path_coords = [(e["latitude"], e["longitude"]) for e in geo_events]
        folium.PolyLine(
            path_coords,
            color="blue",
            weight=2,
            opacity=0.6,
            dash_array="5 10",
            tooltip="Drone patrol path",
        ).add_to(m)

        # individual event markers
        for e in geo_events:
            risk = e.get("risk_level", "low")
            color = risk_colors.get(risk, "gray")
            is_alert = bool(e.get("is_alert"))
            radius = 12 if is_alert else 7

            popup_html = (
                f"<b>Frame {e['frame_id']}</b><br>"
                f"Time: {e['timestamp']}<br>"
                f"Location: {e['location']}<br>"
                f"Risk: {risk.upper()}<br>"
                f"Activity: {e.get('activity', 'N/A')}<br>"
                f"Objects: {e.get('objects', 'N/A')}"
            )

            folium.CircleMarker(
                location=[e["latitude"], e["longitude"]],
                radius=radius,
                color=color,
                fill=True,
                fill_color=color,
                fill_opacity=0.7,
                popup=folium.Popup(popup_html, max_width=300),
                tooltip=f"Frame {e['frame_id']} [{risk}]",
            ).add_to(m)

        # heatmap layer weighted by risk
        risk_weights = {"low": 0.3, "medium": 0.6, "high": 1.0}
        heat_data = [
            [e["latitude"], e["longitude"],
             risk_weights.get(e.get("risk_level", "low"), 0.3)]
            for e in geo_events
        ]
        HeatMap(heat_data, radius=25, blur=15, name="Risk Heatmap").add_to(m)

        folium.LayerControl().add_to(m)

        # render map as raw HTML — st_folium has known rendering bugs
        map_html = m._repr_html_()
        components.html(map_html, height=550, scrolling=False)
