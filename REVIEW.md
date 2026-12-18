# Local review

Install requirements-review.txt in a Python 3.12 virtual environment. Run the following commands in separate terminals from the repository root.

```sh
.venv/bin/python -m uvicorn src.telemetry:app --host 127.0.0.1 --port 8100
.venv/bin/python -m streamlit run review.py --server.address 127.0.0.1 --server.port 8501
```

Open http://127.0.0.1:8501 for incident replay and fleet health. Incident replay processes the 20 synthetic camera descriptions through fallback analysis, rules and a temporary SQLite store. Grouping by device, zone, severity and rule within two minutes applies only to the report. The fleet chart starts with two synthetic devices. Use http://127.0.0.1:8100/docs to submit observations, select local observations and refresh. No hardware, live footage or API key is needed.

This loopback-only telemetry server stores up to 500 observations in process memory for up to 100 device names. It has no authentication. Use one process and synthetic samples. Restarting clears history. GPS, battery, gap and altitude checks are illustrative. A flag is not evidence of an actual security incident. No control commands are generated.

The separate full pipeline in main.py uses remote models and the full requirements.txt. It now streams video, records deterministic alerts with the event and tolerates optional indexing errors. The offline tests substitute model responses and embeddings. No real flight, production cloud, biometric identification or live provider validation is included.
