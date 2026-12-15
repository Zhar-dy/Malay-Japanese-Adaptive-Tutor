"""FastAPI entry point for the Malay-Japanese Adaptive Tutor."""
import mimetypes
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app import rag_adapter
from backend.app.services import cases, level, store
from backend.app.config import ROOT, load_settings
from backend.app.routers import annotate, evalcases, export, health, level as level_router, practice, rag, tts

# Some Windows PCs map .js to text/plain in the registry, and browsers then block
# the module script. Set the types here so the page works on any PC.
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

settings = load_settings()


@asynccontextmanager
async def lifespan(app):
    # Runs ONCE when the server starts, before the first request.
    app.state.settings = settings
    store.init_db(settings.app_db_path)
    app.state.cases = cases.load_cases()
    # The BERT level check loads its model in the background, so startup stays fast.
    app.state.level = level.LevelEstimator(settings.classifier_dir)
    app.state.level.warm_up()
    try:
        app.state.index_info, app.state.entries = rag_adapter.load_index(settings.index_path)
        app.state.entries = app.state.entries + rag_adapter.load_extra_entries(settings.extra_index_path, app.state.index_info)
        app.state.index_error = None
    except Exception as exc:
        # Keep the server running so /api/health can explain what is wrong.
        app.state.index_info, app.state.entries = None, []
        app.state.index_error = str(exc)
    yield
    # Code after `yield` runs once when the server stops (nothing to clean up yet).


app = FastAPI(
    title="Malay-Japanese Adaptive Tutor",
    description="Japanese tutor for Malaysian learners using RAG and scaffolding",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(rag.router)
app.include_router(health.router)
app.include_router(evalcases.router)
app.include_router(practice.router)
app.include_router(annotate.router)
app.include_router(level_router.router)
app.include_router(tts.router)
app.include_router(export.router)

# Serve the web page. Mounted LAST so the /api/... routes are matched first.
app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")