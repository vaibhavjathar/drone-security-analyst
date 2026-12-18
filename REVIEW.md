# Local review

Install requirements-review.txt in a Python 3.12 virtual environment. Run the following commands in separate terminals from the repository root.

```sh
.venv/bin/python -m uvicorn src.telemetry:app --host 127.0.0.1 --port 8100
.venv/bin/python -m streamlit run review.py --server.address 127.0.0.1 --server.port 8501
```

Open http://127.0.0.1:8501 for incident replay and fleet health. Incident replay processes the 20 synthetic camera descriptions through fallback analysis, rules and a temporary SQLite store. Grouping by device, zone, severity and rule within two minutes applies only to the report. The fleet chart starts with two synthetic devices. Use http://127.0.0.1:8100/docs to submit observations, select local observations and refresh. No hardware, live footage or API key is needed.

This loopback-only telemetry server stores up to 500 observations in process memory for up to 100 device names. It has no authentication. Use one process and synthetic samples. Restarting clears history. GPS, battery, gap and altitude checks are illustrative. A flag is not evidence of an actual security incident. No control commands are generated.

The separate full pipeline in main.py uses remote models and the full requirements.txt. It now streams video, records deterministic alerts with the event and tolerates optional indexing errors. The offline tests substitute model responses and embeddings. No real flight, production cloud, biometric identification or live provider validation is included.

## Real model inspection on Apple Silicon

Compile once with `mkdir -p .runtime && swiftc vision.swift -o .runtime/vision`. Start review.py, select AI video inspection and analyze either the sample or an uploaded clip. The default mode passes JPEG frames to Apple Vision locally. The frame selector samples at most eight evenly spaced frames. These tags do not establish motion, counts, identity or risk.

For local notes start the email project's model_server.py on port 8090. Qwen selects evidence IDs, and only the corresponding observations are displayed. Invalid references are discarded. The sidebar's incident review remains a separate simulation.

For optional cloud captions put GROQ_API_KEY and GROQ_VISION_MODEL=qwen/qwen3.8-27b in drone/.env, restart Streamlit, and explicitly select Groq before analyzing. Only sample clips you may share should be used. This option sends selected frames to the provider. The local note step remains independent.

Set TELEMETRY_DB=.runtime/fleet.db when starting uvicorn to retain samples across starts. Run one process. The database includes locations and timestamps, has no automatic expiration and should remain private. Use synthetic coordinates. With the variable unset the original memory-only behavior remains.

### Local telemetry recovery

The first open of a legacy readings database replays its history once. Fleet checkpoints then preserve the most recent sample per device every 500 observations. The two newest checkpoints allow a single writer to restore the last 500 visible readings and their anomaly context by replaying at most 999 consecutive rows. The original readings are kept. Protect the database and checkpoints together because both can include location data.
