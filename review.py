import json
from tempfile import TemporaryDirectory
import streamlit as st
from src.logger import EventLogger
from src.replay import replay

st.set_page_config(page_title="Flight review", layout="wide")
st.caption("FLIGHT REVIEW   /   DEMO 01   /   SYNTHETIC DATA")
st.title("Incident review")
st.write("Review a simulated day of observations. Each finding links back to its source frame.")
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
