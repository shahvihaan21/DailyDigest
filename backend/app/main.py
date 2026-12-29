import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.routes import router as api_router
from backend.app.config import PROJECT_ROOT, get_settings
from backend.app.database.session import SessionLocal, init_db
from backend.app.services.scheduler import start_scheduler, stop_scheduler
from backend.app.services.seed_service import seed_database


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("daily_digest")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description="Client-agnostic REST API for Daily Digest Web V1 and future Android client.",
        version="1.0.0",
        lifespan=lifespan,
    )

    # Allow local web development and future mobile/client integrations
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # Prevent stale browser caching of HTML/CSS/JS across local updates
    @app.middleware("http")
    async def no_cache_frontend_assets(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith("/css/") or path.startswith("/js/"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
        return response

    @app.exception_handler(Exception)
    async def safe_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal server error occurred."},
        )

    app.include_router(api_router)

    frontend_dir = Path(PROJECT_ROOT) / "frontend"
    if frontend_dir.exists():
        app.mount("/css", StaticFiles(directory=frontend_dir / "css"), name="css")
        app.mount("/js", StaticFiles(directory=frontend_dir / "js"), name="js")
        if (frontend_dir / "assets").exists():
            app.mount("/assets", StaticFiles(directory=frontend_dir / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_index():
            return FileResponse(frontend_dir / "index.html")

        @app.get("/favicon.ico", include_in_schema=False)
        def serve_favicon():
            return FileResponse(frontend_dir / "assets" / "favicon.svg", media_type="image/svg+xml")

    return app


app = create_app()
