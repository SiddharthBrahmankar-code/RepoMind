"""
main.py — FastAPI server for RepoMind.

Exposes REST endpoints for repository ingestion, querying, and
architecture generation.  Also serves the static frontend.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, HttpUrl

from .rag_engine import RAGEngine

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

# ── Lifespan ────────────────────────────────────────────────────────────

engine = RAGEngine()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    # Nothing special on startup; engine is already initialised.
    yield
    # Cleanup if needed in the future.


# ── App ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="RepoMind",
    description="AI-powered codebase analysis — RAG for repositories.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Request / Response models ──────────────────────────────────────────


class IngestRequest(BaseModel):
    repo_url: HttpUrl


class IngestResponse(BaseModel):
    status: str
    repo: str
    files_scanned: int
    code_units: int
    chunks_indexed: int


class QueryRequest(BaseModel):
    question: str
    top_k: int = 5


class QueryResponse(BaseModel):
    answer: str
    context: str = ""
    sources: list[dict]


class ArchitectureResponse(BaseModel):
    summary: str


class ImageResponse(BaseModel):
    image_base64: str
    description: str


# ── Endpoints ───────────────────────────────────────────────────────────


@app.get("/health", tags=["System"])
async def health():
    """Health-check endpoint."""
    return {"status": "ok"}


@app.post("/ingest", response_model=IngestResponse, tags=["Pipeline"])
async def ingest(request: IngestRequest):
    """Clone and index a GitHub repository."""
    try:
        result = engine.ingest(str(request.repo_url))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return IngestResponse(status="success", **result)


@app.get("/repos", tags=["Pipeline"])
async def list_repos():
    """List already-cloned repositories available for loading."""
    return {"repos": engine.list_cached_repos(), "loaded": engine.repo_name}


class LoadCachedRequest(BaseModel):
    repo_name: str


@app.post("/load-cached", response_model=IngestResponse, tags=["Pipeline"])
async def load_cached(request: LoadCachedRequest):
    """Re-index an already-cloned repo without re-cloning."""
    try:
        result = engine.load_cached(request.repo_name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return IngestResponse(status="success", **result)


@app.post("/query", response_model=QueryResponse, tags=["RAG"])
async def query(request: QueryRequest):
    """Ask a question about the ingested repository."""
    result = engine.query(request.question, top_k=request.top_k)
    return QueryResponse(**result)


@app.get("/architecture", response_model=ArchitectureResponse, tags=["RAG"])
async def architecture():
    """Generate an architecture summary with a Mermaid diagram."""
    result = engine.generate_architecture()
    return ArchitectureResponse(**result)


@app.get("/generate-image", response_model=ImageResponse, tags=["RAG"])
async def generate_image():
    """Generate a visual architecture diagram using Google Imagen."""
    result = engine.generate_architecture_image()
    return ImageResponse(**result)


# ── Frontend ────────────────────────────────────────────────────────────


@app.get("/", include_in_schema=False)
async def root():
    """Serve the frontend SPA."""
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

