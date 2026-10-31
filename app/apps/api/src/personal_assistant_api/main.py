from fastapi import FastAPI

from personal_assistant_api.agent_api import router as agent_router
from personal_assistant_api.api import router as api_router
from personal_assistant_api.capture_api import alert_router, decide_router, nudge_router
from personal_assistant_api.capture_api import router as capture_router

app = FastAPI(
    title="Personal Assistant Harness API",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
)
app.include_router(api_router)
app.include_router(capture_router)
app.include_router(decide_router)
app.include_router(nudge_router)
app.include_router(alert_router)
app.include_router(agent_router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Return liveness for the API."""
    return {"status": "ok"}


@app.get("/ready", tags=["health"])
def ready() -> dict[str, str]:
    """Return readiness for the API."""
    return {"status": "ready"}
