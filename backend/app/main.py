import logging
from contextlib import asynccontextmanager

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .api import auth, claims, eval as eval_api, ops
from .core.config import ROOT, get_settings
from .core.db import SessionLocal
from .services import decisions
from .services.policy import reader
from .services.policy.catalog import get_catalog
from .workers import pipeline, queue

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("alembic").setLevel(logging.WARNING)


def migrate():
    cfg = Config(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.env == "production" and not s.secret_key:
        raise RuntimeError("STARR_SECRET_KEY must be set in production")
    migrate()
    get_catalog()  # fail at start-up, not on the first claim, if a policy wording cannot be read
    with SessionLocal() as db:
        auth.bootstrap(db)
    pipeline.recalculate_outdated()
    queue.start()
    decisions.start()
    reader.start()
    yield
    reader.stop()
    queue.stop()
    decisions.stop()


app = FastAPI(title="Starr Intelligence", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","), allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def headers(request: Request, call_next):
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    return r


@app.get("/api/health", tags=["operations"])
def health():
    return {"status": "ok", "workers": queue.alive()}


for r in (eval_api.router, auth.router, claims.router, ops.router):
    app.include_router(r)


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    """Serve the built frontend; unknown paths return index.html so client-side routes can be reloaded."""
    dist = get_settings().frontend_dir.resolve()
    if path.startswith("api/"):
        return JSONResponse({"detail": "Not found"}, 404)
    f = (dist / path).resolve()
    if path and f.is_file() and f.is_relative_to(dist):
        return FileResponse(f)
    index = dist / "index.html"
    return FileResponse(index, headers={"Cache-Control": "no-cache"}) if index.exists() else JSONResponse({"detail": "Frontend is not built"}, 404)
