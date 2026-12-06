import logging
import os
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import analyze, ask, change_detection, earth, health, history, live, map_command, mission, monitoring, report, satellite
from app.config import get_settings
from app.database.db import init_db
from app.services.monitoring_worker import monitoring_loop

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("satquery")

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.upload_dir, exist_ok=True)
    os.makedirs("../reports", exist_ok=True)
    os.makedirs("../data", exist_ok=True)
    init_db()
    logger.info("SatQuery AI backend started in LIVE mode")
    monitor_task = asyncio.create_task(monitoring_loop())
    yield
    monitor_task.cancel()
    try:
        await monitor_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="SatQuery AI API",
    description="Backend for SatQuery AI — a multimodal remote sensing assistant.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")

app.include_router(health.router, prefix="/api", tags=["Health"])
app.include_router(analyze.router, prefix="/api", tags=["Analysis"])
app.include_router(ask.router, prefix="/api", tags=["Ask SatQuery"])
app.include_router(change_detection.router, prefix="/api", tags=["Change Detection"])
app.include_router(report.router, prefix="/api", tags=["Reports"])
app.include_router(history.router, prefix="/api", tags=["History"])
app.include_router(live.router, prefix="/api", tags=["Live Earth"])
app.include_router(earth.router, prefix="/api", tags=["Earth Intelligence"])
app.include_router(mission.router, prefix="/api", tags=["Mission Mode"])
app.include_router(map_command.router, prefix="/api", tags=["Map Copilot"])
app.include_router(monitoring.router, prefix="/api", tags=["Monitoring"])
app.include_router(satellite.router, prefix="/api", tags=["Satellite Data"])


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    # Ensure clients always get a clean {"detail": "..."} shape, never a stack trace.
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc: Exception):
    logger.exception("Unhandled error")
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred. Please try again."},
    )
