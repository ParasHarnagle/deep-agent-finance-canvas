"""
Standalone server for testing lc_workflows in isolation.

Usage:
    source /path/to/venv/bin/activate
    python -m lc_workflows.server

Then open http://localhost:3000 (React test app) which proxies /lc_wf to :8000.
"""
# Load .env FIRST — same as app/main.py — so that `app`, `environment`,
# `LOCAL_DEV`, AWS keys, etc. are available to every downstream module.
from dotenv import load_dotenv
load_dotenv()
import logging
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from lc_workflows.routes import router

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="LC Workflows — Deep Agents Test Server",
    description="Isolated workflow agent system using LangGraph + Skills pattern",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "lc_workflows"}


if __name__ == "__main__":
    uvicorn.run("lc_workflows.server:app", host="0.0.0.0", port=8000, reload=True)
