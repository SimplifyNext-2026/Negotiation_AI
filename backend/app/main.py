import asyncio
from contextlib import asynccontextmanager, suppress
from backend.app.negotiation.worker import run_worker
from backend.app.api import negotiations, simulator
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.api import (
    chat,
    conversations,
    imports,
    listings,
    outreach,
    requirements,
    websocket,
)
from backend.app.config import settings
from backend.app.persistence.database import store


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(run_worker())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="Agentic Property Negotiation Demo", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(imports.router)
app.include_router(chat.router)
app.include_router(listings.router)
app.include_router(outreach.router)
app.include_router(conversations.router)
app.include_router(websocket.router)
app.include_router(requirements.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    with store.connect() as connection:
        connection.execute("SELECT 1").fetchone()
    return {"status": "ready", "database": "reachable"}

app.include_router(negotiations.router)
app.include_router(simulator.router)
