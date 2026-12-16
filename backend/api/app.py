#This is the FastAPI web server file.
#Each route below receives an HTTP request from the React frontend (or /docs),
#calls SearchService in engine.py, and sends the Python dict back as JSON.

import os
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.api.engine import SearchService

#Paths relative to the repository root.
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_CSV_50K = os.path.join(_REPO_ROOT, "data", "sample", "games_top50k.csv.gz")
_CSV_1K = os.path.join(_REPO_ROOT, "data", "sample", "sample_1000.csv")
DEFAULT_CSV = _CSV_50K if os.path.exists(_CSV_50K) else _CSV_1K

INDEX_DIR = os.getenv("DSA_INDEX_DIR", os.path.join(_REPO_ROOT, "data", "index"))
CSV_PATH = os.getenv("DSA_CSV_PATH", DEFAULT_CSV)
GLOVE_PATH = os.getenv("DSA_GLOVE_PATH")
FRONTEND_DIST = os.path.join(_REPO_ROOT, "frontend", "dist")

#Holds the single SearchService instance loaded when the server starts.
service: Optional[SearchService] = None


#Lifespan runs once at startup (loads the index into memory) and once at shutdown.
@asynccontextmanager
async def lifespan(app: FastAPI):
    global service
    service = SearchService(
        index_dir=INDEX_DIR,
        glove_path=GLOVE_PATH,
        csv_path=CSV_PATH,
        repo_root=_REPO_ROOT,
    )
    yield


app = FastAPI(title="Steam DSA Search Engine API", lifespan=lifespan)

#Allow local Vite dev server (localhost:5173) or another frontend origin to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


#Request body schema for adding a game manually from the UI form.
class ManualDocumentBody(BaseModel):
    app_id: Optional[int] = None
    name: str
    short_description: str = ""
    description: str = ""
    header_image: str = ""
    release_date: str = ""
    positive_ratio: float = 0.815
    review_count: int = 0
    recommendations: int = 0
    peak_ccu: int = 0
    genres: List[str] = []
    categories: List[str] = []
    developers: List[str] = []
    publishers: List[str] = []


#Request body schema for switching between sample/full datasets.
class SelectDatasetBody(BaseModel):
    dataset_id: str


def _get_service() -> SearchService:
    if service is None:
        raise HTTPException(status_code=503, detail="Search index is still starting up.")
    return service


#==================== READ ENDPOINTS ====================

@app.get("/api/health")
def api_health():
    return {"status": "ok", "ready": service is not None}


@app.get("/api/search")
def api_search(
    q: str = Query(..., min_length=1),
    mode: str = Query("hybrid"),
    page: int = Query(1, ge=1),
    limit: int = Query(12, ge=1, le=50),
    sort: str = Query("relevance"),
    genre: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
):
    return _get_service().search(
        query=q,
        mode=mode,
        page=page,
        limit=limit,
        sort=sort,
        genre=genre,
        category=category,
    )


@app.get("/api/suggest")
def api_suggest(q: str = Query("")):
    return _get_service().suggest(q)


@app.get("/api/discover")
def api_discover():
    return _get_service().discover()


@app.get("/api/games/{app_id}")
def api_get_game(app_id: int):
    game = _get_service().get_game(app_id)
    if game is None:
        raise HTTPException(status_code=404, detail=f"Game {app_id} not found.")
    return game


@app.get("/api/stats")
def api_stats():
    return _get_service().stats()


@app.get("/api/datasets")
def api_datasets():
    return _get_service().get_datasets()


@app.post("/api/datasets/select")
def api_select_dataset(body: SelectDatasetBody):
    try:
        return _get_service().select_dataset(body.dataset_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except MemoryError:
        raise HTTPException(
            status_code=503,
            detail="Insufficient memory to load this dataset on the current server.",
        )


#==================== NON-BLOCKING ADD GAME ENDPOINTS ====================

@app.post("/api/documents/manual", status_code=202)
def api_add_manual(body: ManualDocumentBody, background_tasks: BackgroundTasks):
    svc = _get_service()
    job_id = svc.create_job(app_id=body.app_id or 0)
    #Queue the indexing work in the background so this request finishes immediately.
    background_tasks.add_task(svc.run_manual_job, job_id, body.model_dump())
    return {"job_id": job_id, "status": "indexing", "app_id": body.app_id or 0}


@app.post("/api/documents/upload", status_code=202)
async def api_upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
):
    svc = _get_service()
    raw_bytes = await file.read()
    job_id = svc.create_job(app_id=0)
    background_tasks.add_task(svc.run_upload_job, job_id, file.filename, raw_bytes, name)
    return {"job_id": job_id, "status": "indexing", "app_id": 0}


@app.get("/api/documents/status/{job_id}")
def api_job_status(job_id: str):
    job = _get_service().jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


#==================== STATIC FRONTEND SERVING ====================
#Mounted last so /api/* and /docs always take priority over frontend routes.

if os.path.isdir(FRONTEND_DIST):
    assets_dir = os.path.join(FRONTEND_DIST, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def serve_frontend(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found.")
        candidate = os.path.join(FRONTEND_DIST, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"))
