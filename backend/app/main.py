import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import engine, Base, AsyncSessionLocal, get_db
from app.api.v1.auth import router as auth_router
from app.api.v1.appointments import router as appointments_router
from app.api.v1.profiles import router as profiles_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.documents import router as documents_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.reports import router as reports_router
from app.api.v1.analysis import router as analysis_router
from app.api.v1.medical_records import router as medical_records_router
from app.api.v1.scans import router as scans_router
from app.api.v1.assessments import router as assessments_router
from app.api.v1.review_requests import router as review_requests_router
from app.api.v1.community import router as community_router
from app.api.v1.doctor_uploads import router as doctor_uploads_router


logger = logging.getLogger(__name__)


app = FastAPI(
    title="MediCue AI Backend",
    description="Backend API for MediCue AI healthcare platform",
    version="1.0.0",
)

# CORS middleware - configured for frontend origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Cookie", "Set-Cookie", "Authorization"],
    expose_headers=["Set-Cookie"],
)

# Include auth routes (no /api/v1 prefix to match frontend contracts)
app.include_router(auth_router)

# Include profile and dashboard routes
app.include_router(profiles_router)

# Include appointment and case management routes
app.include_router(appointments_router)

# Include medical records and reports routes
app.include_router(medical_records_router)

# Include secure X-ray scan routes
app.include_router(scans_router)

# Include AI analysis routes
app.include_router(analysis_router)

# Include RAG assistant and knowledge base routes
app.include_router(assistant_router)
app.include_router(knowledge_router)

# Include medical document, OCR and PDF report routes
app.include_router(documents_router)
app.include_router(reports_router)

# Include doctor assessments and patient/doctor review requests
app.include_router(assessments_router)
app.include_router(review_requests_router)

# Include patient doctor discovery and community programs
app.include_router(community_router)

# Include doctor-side X-ray upload (patient-linked and independent)
app.include_router(doctor_uploads_router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    errors = []
    for error in exc.errors():
        error = dict(error)
        ctx = error.get("ctx")
        if ctx:
            error["ctx"] = {k: str(v) for k, v in ctx.items()}
        errors.append(error)
    return JSONResponse(
        status_code=422,
        content={"detail": errors},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.exception(
        "unhandled_exception method=%s path=%s",
        request.method,
        request.url.path,
    )
    headers: dict[str, str] = {}
    origin = request.headers.get("origin")
    if origin and origin in settings.CORS_ORIGINS:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"
        headers["Vary"] = "Origin"
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
        headers=headers,
    )


@app.on_event("startup")
async def startup():
    """Initialize SQLite dev tables when enabled; use Alembic for PostgreSQL."""
    is_sqlite = engine.dialect.name == "sqlite"
    if settings.DB_AUTO_CREATE_TABLES and is_sqlite:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    # Enable WAL mode only on SQLite so concurrent connections see committed data.
    if is_sqlite:
        async with AsyncSessionLocal() as session:
            await session.execute(text("PRAGMA journal_mode=WAL"))
            await session.commit()


@app.get("/health")
async def health():
    return {"status": "ok"}