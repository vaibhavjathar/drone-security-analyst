"""Local HTTP transport for fleet observations."""
import os
from fastapi import FastAPI, HTTPException
from src.fleet import Fleet, Sample, demo, evaluate

app = FastAPI(title="Local fleet health")
fleet = Fleet(os.getenv("TELEMETRY_DB"))


@app.post("/observations")
def observe(point: Sample):
    try:
        return fleet.observe(point)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@app.get("/observations")
def observations():
    with fleet.lock:
        return list(fleet.rows)
