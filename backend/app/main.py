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
from backend.app.whatsapp import webhook


app = FastAPI(title="Agentic Rental Search Demo")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173"],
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
app.include_router(webhook.router)
app.include_router(requirements.router)


@app.get("/health")
def health():
    return {"status": "ok"}
