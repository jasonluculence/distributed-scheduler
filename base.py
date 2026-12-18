"""Loopback-only HTTP boundary for a single-user workspace."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
ROOT = Path(__file__).resolve().parent


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if (
            origin and origin != str(request.base_url).rstrip("/")
        ) or request.headers.get("content-type", "").split(";")[
            0
        ] != "application/json":
            return JSONResponse(
                {"detail": "Only same-origin JSON writes are supported"}, 403
            )
        length = request.headers.get("content-length", "")
        if not length.isdigit() or len(length) > 8 or int(length) > 2_000_000:
            return JSONResponse({"detail": "Request size limit is 2 MB"}, 413)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


app.mount("/dist", StaticFiles(directory=ROOT / "dist", check_dir=False))


@app.exception_handler(ValueError)
def invalid(request, error):
    return JSONResponse({"detail": str(error)}, 400)


@app.get("/api/health")
def health():
    return {"status": "ok"}
