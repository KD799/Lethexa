
import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.database import get_app_connection

from app.api.requests import router as requests_router
from app.api.verification import router as verification_router
from app.api.approvals import router as approvals_router
from app.api.deletion import router as deletion_router
from app.api.audit import router as audit_router
from app.api.reports import router as reports_router
from app.api.discovery import router as discovery_router
from app.api.finding_reviews import router as finding_reviews_router
from app.api.auth import router as auth_router
from app.api.rag import router as rag_router
from app.api.webhooks import router as webhooks_router
from app.api.compliance import router as compliance_router
from app.api.organizations import router as organizations_router
from app.api.sources import router as sources_router


# Configure application logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger(__name__)


app = FastAPI(
    title="PII Discovery & DSR Orchestrator",
    description="Backend system for privacy requests and PII discovery",
    version="1.0.0",
)

# CORS: read comma-separated origins from CORS_ORIGINS, allow Vercel previews + local dev
_cors_raw = os.getenv("CORS_ORIGINS", "")
_cors_origins = [o.strip().rstrip("/") for o in _cors_raw.split(",") if o.strip()]
for _local in ("http://localhost:3000", "http://127.0.0.1:3000"):
    if _local not in _cors_origins:
        _cors_origins.append(_local)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=r"^https://[a-zA-Z0-9-]+\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {
        "message": "Welcome to PII Discovery Backend",
        "status": "running",
    }


@app.get("/health")
def health_check():
    conn = None

    try:
        conn = get_app_connection()

        with conn.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()

        return {
            "status": "healthy",
            "service": "DSR Orchestrator",
            "database": "connected",
        }

    except Exception:
        logger.exception("HEALTH CHECK DATABASE ERROR")

        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "service": "DSR Orchestrator",
                "database": "unavailable",
            },
        )

    finally:
        if conn is not None:
            conn.close()


# Register API routers
app.include_router(requests_router)
app.include_router(verification_router)
app.include_router(deletion_router)
app.include_router(approvals_router)
app.include_router(audit_router)
app.include_router(reports_router)
app.include_router(discovery_router)
app.include_router(finding_reviews_router)
app.include_router(auth_router)
app.include_router(rag_router)
app.include_router(webhooks_router)
app.include_router(compliance_router)
app.include_router(organizations_router)
app.include_router(sources_router)
