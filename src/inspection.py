"""Interactive inspection. Remote processing always requires explicit selection."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import streamlit as st
from src.live_review import describe, frames, summarize, ROOT


def render():
    st.write("Sample a clip, inspect the model's evidence, then check the note against the original frames.")
    upload = st.file_uploader("Use your own video or leave empty for the repository sample",
                              type=["mp4", "avi", "mov"])
    count = st.slider("Frames to inspect", 1, 8, 3)
    cloud = st.checkbox("Send selected frames to Groq instead of using Apple Vision", value=False)
    if cloud and not os.getenv("GROQ_API_KEY"):
        st.error("Set GROQ_API_KEY in drone/.env and restart Streamlit for cloud vision.")
        return
    if not cloud:
        st.caption("Apple Vision processes frames on this Mac. Qwen receives only the labels and frame numbers.")
    signature = (getattr(upload, "file_id", None), cloud, count)
    if st.button("Analyze video", type="primary"):
        st.session_state.pop("inspection", None)
        with TemporaryDirectory() as tmp:
            path = ROOT / "data" / "night_video.mp4"
            if upload:
                path = Path(tmp) / ("clip" + Path(upload.name).suffix)
                path.write_bytes(upload.getvalue())
            samples, evidence = [], []
            try:
                with st.spinner("Inspecting sampled frames…"):
                    for index, jpeg in frames(path, count):
                        samples.append(jpeg)
                        evidence.append(dict(frame=index, **describe(jpeg, cloud)))
                st.session_state.inspection = (signature, samples, evidence)
            except Exception as exc:
                st.error(f"Frame analysis unavailable ({type(exc).__name__}). Verify the file and vision setup.")
                return
    if "inspection" not in st.session_state or st.session_state.inspection[0] != signature:
        return
    _, samples, evidence = st.session_state.inspection
    for jpeg, item in zip(samples, evidence):
        with st.container(border=True):
            a, b = st.columns(2)
            a.image(jpeg, caption=f'Frame {item["frame"]}')
            b.write(item["model"])
            if cloud:
                b.text(item["description"])
            else:
                for tag in item["labels"]:
                    b.progress(float(tag["score"]), text=f'{tag["label"]} · {tag["score"]:.0%}')
                if not item["labels"]:
                    b.info("No scene labels met the threshold.")
    st.caption("Scores are scene classifier outputs. They do not establish an incident or a person's intent.")
    if st.button("Draft inspection note with local Qwen"):
        try:
            with st.spinner("Generating note…"):
                st.session_state.note = (json.dumps(evidence), summarize(evidence))
        except Exception:
            st.error("Local language model unavailable. Start model_server.py and retry.")
    key, note = st.session_state.get("note", ("", ""))
    report = {"frames": evidence}
    if key == json.dumps(evidence):
        st.caption("Model-selected evidence. Tags can overlap and do not indicate counts or movement.")
        st.text(note)
        report["unverified_model_note"] = note
    st.download_button("Export evidence", json.dumps(report, indent=2), "inspection.json")
