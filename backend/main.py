import asyncio
import logging
import math
import sys

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import json

from sqlalchemy import text
from backend.database import init_db
from backend.api.routes import router
from backend.api.auth import router as auth_router, _ensure_default_admin
from backend.api.settings_routes import router as settings_router
from backend.ingestion.scheduler import create_scheduler, run_initial_ingestion

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("vantage")


async def _background_ingestion(scheduler):
    try:
        await run_initial_ingestion()
        logger.info("Initial ingestion complete — triggering first analysis cycle")
        from backend.ingestion.scheduler import (
            _run_news_nlp, _run_entity_extraction, _run_ml_analysis,
            _run_policy_extraction, _run_continuous_discovery,
            _run_cyber_intel, _run_entity_enrichment,
        )
        await _run_news_nlp()
        await _run_entity_extraction()
        await _run_ml_analysis()
        await _run_policy_extraction()
        logger.info("First analysis cycle complete")
        await _run_continuous_discovery()
        await _run_cyber_intel()
        await _run_entity_enrichment()
        logger.info("Deep scans complete — platform fully populated")
    except Exception as e:
        logger.error(f"Initial ingestion failed: {e}")
    finally:
        scheduler.start()
        logger.info("Scheduler started — recurring jobs will now fire on their intervals")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("VANTAGE starting up")

    init_db()
    logger.info("Database initialised")

    from backend.database import SessionLocal
    db = SessionLocal()
    _ensure_default_admin(db)
    db.close()

    # Create scheduler but don't start yet — _background_ingestion starts it
    # after initial data load completes, preventing duplicate job runs
    scheduler = create_scheduler()

    # Run initial data load in background so the API is immediately available
    ingestion_task = asyncio.create_task(_background_ingestion(scheduler))

    yield

    ingestion_task.cancel()
    scheduler.shutdown(wait=False)
    logger.info("VANTAGE shutting down")


class _NaNSafeEncoder(json.JSONEncoder):
    def default(self, o):
        return super().default(o)

    def iterencode(self, o, _one_shot=False):
        return super().iterencode(_sanitize(o), _one_shot)


def _sanitize(obj):
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, str) and obj.lower() == 'nan':
        return None
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    return obj


class NaNSafeResponse(JSONResponse):
    def render(self, content) -> bytes:
        return json.dumps(
            content, ensure_ascii=False, allow_nan=False, default=str,
            cls=_NaNSafeEncoder,
        ).encode("utf-8")


app = FastAPI(
    title="VANTAGE",
    description="Autonomous Geopolitical & Cyber Intelligence Platform",
    version="0.1.0",
    lifespan=lifespan,
    default_response_class=NaNSafeResponse,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
app.include_router(auth_router)
app.include_router(settings_router)


@app.get("/health")
def health():
    from backend.database import SessionLocal
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        db_ok = True
    except Exception:
        db_ok = False
    gpu = False
    try:
        import torch
        gpu = torch.cuda.is_available()
    except Exception:
        pass
    return {"status": "operational" if db_ok else "degraded", "platform": "VANTAGE", "database": db_ok, "gpu": gpu}
