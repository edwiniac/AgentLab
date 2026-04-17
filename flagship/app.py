"""FastAPI application for the Meridian Flagship Demo."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sse_starlette.sse import EventSourceResponse

from flagship.orchestrator import FlagshipOrchestrator
from meridian.substrate import MeridianSubstrate

STATIC_DIR = Path(__file__).parent / "static"
DEMO_MODE = os.environ.get("DEMO_MODE", "true").lower() != "false"

app = FastAPI(title="Meridian Flagship Demo", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_substrate = MeridianSubstrate(seed=42)


@app.get("/", response_class=HTMLResponse)
async def index():
    return (STATIC_DIR / "index.html").read_text()


@app.get("/api/incidents")
async def list_incidents():
    incidents = _substrate.get_incidents()
    return [
        {"id": i.id, "title": i.title, "severity": i.severity.value, "status": i.status.value}
        for i in incidents
    ]


@app.get("/api/stream/{incident_id}")
async def stream_run(incident_id: str):
    orchestrator = FlagshipOrchestrator(demo_mode=DEMO_MODE)

    async def generator():
        async for event in orchestrator.stream(incident_id):
            # orchestrator yields pre-formatted "data: {...}\n\n"; strip to raw JSON
            yield event.removeprefix("data: ").strip()

    return EventSourceResponse(generator())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("flagship.app:app", host="0.0.0.0", port=8000, reload=False)
