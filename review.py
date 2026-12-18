import json
from tempfile import TemporaryDirectory
import streamlit as st
from src.logger import EventLogger
from src.replay import replay

st.set_page_config(page_title="Flight review", layout="wide")
st.caption("FLIGHT REVIEW   /   LOCAL WORKSPACE")
view = st.sidebar.radio("Workspace", ["Incident review", "Fleet health", "AI video inspection"])
st.title(view)
if view == "AI video inspection":
    from src.inspection import render
    render()
    st.stop()
if view == "Fleet health":
    from src.telemetry import demo
    import httpx
    import pandas as pd
    live = st.checkbox("Use local observations instead of synthetic data")
    if live:
        st.button("Refresh")
        try:
            response = httpx.get("http://127.0.0.1:8100/observations", timeout=2, trust_env=False)
            response.raise_for_status()
            rows = response.json()
        except httpx.HTTPError:
            st.warning("Start the telemetry API on port 8100.")
            st.stop()
    else:
        rows = demo()
    if not rows:
        st.info("Waiting for the first observation.")
        st.stop()
    st.caption("Passive monitoring · Demo thresholds · No flight controls")
    table = pd.DataFrame(rows)
    st.metric("Devices", table.device.nunique())
    st.line_chart(table, x="timestamp", y="battery", color="device")
    flagged = [r for r in rows if r["reasons"]]
    st.write(f"{len(flagged)} flagged observations")
    for row in reversed(flagged):
        st.text(f'{row["device"]} · {row["timestamp"]} · ' + " · ".join(row["reasons"]))
    st.download_button("Export health report", json.dumps(rows, indent=2), "health.json")
    st.stop()
st.write("Review a simulated day of observations. Each finding refers back to its source frame.")
if "report" not in st.session_state:
    with TemporaryDirectory() as folder:
        st.session_state.report = replay(EventLogger(folder + "/demo.db"))
report = st.session_state.report
items = report["incidents"]
a, b, c = st.columns(3)
a.metric("Frames", report["frames"])
b.metric("Rule matches", report["findings"])
c.metric("Grouped incidents", len(items))
severity = st.radio("Severity", ["All", "Critical", "Warning"], horizontal=True)
st.download_button("Download incident report", json.dumps(report, indent=2), "incidents.json")
for item in items:
    if severity != "All" and item["severity"] != severity.lower():
        continue
    with st.container(border=True):
        st.subheader(f'{item["timestamp"]} · {item["location"].title()} · {item["severity"].title()}')
        st.write(item["description"])
        st.caption(f'Rule: {item["rule"]} · Frames: {item["frames"]}')
        st.text(item["evidence"])
