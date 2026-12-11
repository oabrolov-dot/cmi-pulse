from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException as FastAPIHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.db import init_db
from app.etl.real_ingest import ensure_real_datasets
from app.etl.seed_data import seed_all
from app.etl.tz_updates import apply_tz_updates
from app.routers import admin, api, pages

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    seed_all(force=False)
    init_db()
    apply_tz_updates()
    ensure_real_datasets()

    app = FastAPI(
        title="CMI — Critical Minerals Intelligence API",
        version="2026.12",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=".*",
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_security_and_cache_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:; "
            "style-src 'self' 'unsafe-inline'; "
            "font-src 'self' data:; "
            "img-src 'self' data: blob: https://*.basemaps.cartocdn.com https://server.arcgisonline.com https://tile.openstreetmap.org; "
            "connect-src 'self' https://*.basemaps.cartocdn.com https://server.arcgisonline.com https://demotiles.maplibre.org; "
            "worker-src 'self' blob:;"
        )
        path = request.url.path
        if path.startswith("/static/"):
            if "v=" in request.url.query:
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            else:
                response.headers["Cache-Control"] = "public, max-age=300"
        elif response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
        return response

    @app.exception_handler(404)
    async def custom_404_handler(request: Request, exc: FastAPIHTTPException):
        path = request.url.path
        if path.startswith("/api/"):
            return JSONResponse({"detail": getattr(exc, "detail", "Not Found")}, status_code=404)
        lang = "ru" if path.startswith("/ru") else ("uz-cyrl" if path.startswith("/uz-cyrl") else ("uz" if path.startswith("/uz") else "en"))
        ctx = pages._ctx(request, lang, "/", "404 — CMI")
        return pages.templates.TemplateResponse(request, "404.html", ctx, status_code=404)

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(api.router)
    app.include_router(admin.router)
    app.include_router(pages.router)
    return app


app = create_app()
