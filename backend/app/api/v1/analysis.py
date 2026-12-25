import asyncio
import logging
import re
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from urllib.parse import quote

from app.ai.errors import GradCAMNotAvailableError, ModelUnavailableError
from app.ai.gradcam import generate_gradcam
from app.ai.hosted_model import (
    HostedModelAdapterError,
    get_hosted_adapter,
)
from app.ai.identification import (
    IdentificationResult,
    region_has_configured_model,
    resolve_region_for_analysis,
)
from app.ai.model import SCAN_CATEGORY_TO_REGION, get_model_registry
from app.ai.preprocessing import prepare_scan_array
from app.api.deps import get_current_user, require_role
from app.api.v1.medical_records import _doctor_can_access_patient, _get_patient_or_404
from app.api.v1.scans import _doctor_scan_or_404, _patient_scan_or_404
from app.core.config import settings
from app.core.database import get_db
from app.models.user import AIAnalysis, Scan, User
from app.schemas.auth import AIAnalysisResponse, ErrorResponse
from app.services.comparison import TORCHXRAYVISION_PATHOLOGY_LABELS
from app.services.storage import StorageError, get_storage

GRADCAM_DISCLAIMER = (
    "AI explanation heatmap only — highlights regions that influenced the model "
    "score. Not a clinical diagnosis or proof of disease location."
)

_PATHOLOGY_LOOKUP: dict[str, str] = {
    label.lower(): label for label in TORCHXRAYVISION_PATHOLOGY_LABELS
}


class GradCamRequest(BaseModel):
    pathology: str | None = None


class GradCamResponse(BaseModel):
    scanId: str
    pathology: str
    score: float | None = None
    targetLayer: str | None = None
    heatmapUrl: str
    gradCamAvailable: bool = True
    disclaimer: str = GRADCAM_DISCLAIMER


def _safe_pathology_slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def _resolve_gradcam_pathology(requested: str | None, analysis: AIAnalysis) -> str:
    candidate = (requested or "").strip()
    if not candidate:
        if analysis.predicted_class and analysis.predicted_class.lower() in _PATHOLOGY_LOOKUP:
            return _PATHOLOGY_LOOKUP[analysis.predicted_class.lower()]
        if isinstance(analysis.confidence_values, dict) and analysis.confidence_values:
            best_label = max(
                analysis.confidence_values,
                key=lambda k: float(analysis.confidence_values[k]),
            )
            if best_label.lower() in _PATHOLOGY_LOOKUP:
                return _PATHOLOGY_LOOKUP[best_label.lower()]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unable to determine a default pathology for Grad-CAM. Please specify one of the 18 labels.",
        )

    canonical = _PATHOLOGY_LOOKUP.get(candidate.lower())
    if not canonical:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported pathology label '{candidate}'. "
                f"Choose one of: {', '.join(TORCHXRAYVISION_PATHOLOGY_LABELS)}."
            ),
        )
    return canonical


def _pathology_heatmap_key(scan: Scan, pathology: str) -> str:
    owner_scope = "patients" if scan.patient_id is not None else "doctors"
    owner_id = scan.patient_id or scan.uploaded_by_id
    slug = _safe_pathology_slug(pathology)
    return f"{owner_scope}/{owner_id}/heatmaps/{scan.id}/{slug}.png"

router = APIRouter()

_analysis_lock = asyncio.Lock()

logger = logging.getLogger(__name__)

_BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_HF_AUTH_PATTERN = re.compile(r"(?i)(X-HF-Authorization\s*[:=]\s*)\S+")
_URL_CREDENTIALS_PATTERN = re.compile(
    r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@"
)
_URL_PATTERN = re.compile(r"(?i)\b(https?://[^\s\"']+)")
_DATA_URI_PATTERN = re.compile(r"(?i)data:[^;,]*;base64,[A-Za-z0-9+/=\s]+")


def _sanitize_hosted_error(
    exc: Exception, sensitive: tuple[str, ...] = ()
) -> str:
    """Return a short diagnostic string safe to log.

    Removes credentials, URL query fragments, and base64 payloads so the
    log never contains HF tokens, authorization headers, image data, or
    other sensitive request contents. Additional sensitive values such as
    the uploaded filename are redacted when supplied.
    """
    message = " ".join(str(exc).split())
    for value in sensitive:
        if value:
            message = message.replace(value, "<redacted>")
    message = _BEARER_PATTERN.sub("Bearer <redacted>", message)
    message = _HF_AUTH_PATTERN.sub(r"\1<redacted>", message)
    message = _DATA_URI_PATTERN.sub("<redacted>", message)
    message = _URL_CREDENTIALS_PATTERN.sub(r"\1<redacted>@", message)

    def _strip_url(url: str) -> str:
        return url.split("?", 1)[0].split("#", 1)[0]

    message = _URL_PATTERN.sub(lambda match: _strip_url(match.group(1)), message)
    return message[:500]


def _response(analysis: AIAnalysis, prefix: str = "/patient") -> AIAnalysisResponse:
    heatmap_storage_key = analysis.heatmap_storage_key or None
    # If the storage key is an external URL (hosted model heatmap), use it
    # directly; otherwise construct the local heatmap endpoint URL.
    if heatmap_storage_key and heatmap_storage_key.startswith(("http://", "https://")):
        heatmap_url = heatmap_storage_key
    elif heatmap_storage_key:
        heatmap_url = f"{prefix}/scans/{analysis.scan_id}/analysis/heatmap"
    else:
        heatmap_url = None
    return AIAnalysisResponse(
        id=str(analysis.id),
        scanId=str(analysis.scan_id),
        modelIdentifier=analysis.model_identifier,
        modelVersion=analysis.model_version,
        status=analysis.status,
        predictedClass=analysis.predicted_class,
        confidence=analysis.confidence,
        confidenceValues=analysis.confidence_values,
        findings=analysis.findings,
        heatmapUrl=heatmap_url,
        gradCamAvailable=analysis.heatmap_storage_key is not None,
        errorMessage=analysis.error_message,
        identifiedRegion=analysis.identified_region,
        identificationSource=analysis.identification_source,
        identificationStatus=analysis.identification_status,
        identificationMessage=analysis.identification_message,
        createdAt=analysis.created_at.isoformat(),
        updatedAt=analysis.updated_at.isoformat(),
    )


def _reset_result(analysis: AIAnalysis) -> None:
    analysis.status = "pending"
    analysis.model_identifier = None
    analysis.model_version = None
    analysis.predicted_class = None
    analysis.confidence = None
    analysis.confidence_values = None
    analysis.findings = None
    analysis.heatmap_storage_key = None
    analysis.error_message = None
    analysis.identified_region = None
    analysis.identification_source = None
    analysis.identification_status = None
    analysis.identification_message = None


async def _run_analysis(scan: Scan, analysis: AIAnalysis, db: AsyncSession) -> None:
    # Resolve body region via identification service.
    identification = resolve_region_for_analysis(scan.scan_category)
    analysis.identified_region = identification.region
    analysis.identification_source = identification.source
    analysis.identification_status = identification.status
    analysis.identification_message = identification.message

    if identification.status != "provided_category":
        analysis.status = "model_unavailable"
        analysis.error_message = (
            f"Body region identification unavailable: {identification.message}"
        )
        await db.commit()
        await db.refresh(analysis)
        return

    region = identification.region

    # Chest region: try hosted model adapter first (opt-in).
    # If it fails, log a sanitized diagnostic and fall through to local weights.
    hosted_attempted = False
    hosted_failed = False
    hosted_completed = False
    if region == "chest":
        adapter = get_hosted_adapter()
        if adapter is not None:
            hosted_attempted = True
            original_filename = ""
            try:
                image_bytes = await asyncio.to_thread(
                    get_storage().read, scan.storage_key
                )
                original_filename = Path(scan.original_filename).name
                result = await adapter.infer(image_bytes, original_filename)
            except Exception as exc:
                # Never log credentials, image contents, or request payloads;
                # the sanitized helper strips tokens, headers, URLs queries,
                # and data URIs from the adapter exception message.
                logger.warning(
                    "Hosted chest inference failed: %s: %s",
                    type(exc).__name__,
                    _sanitize_hosted_error(exc, (original_filename,)),
                )
                hosted_failed = True
            else:
                analysis.model_identifier = result.model_identifier
                analysis.model_version = result.model_version
                analysis.predicted_class = result.predicted_class
                analysis.confidence = result.confidence
                analysis.confidence_values = result.confidence_values
                analysis.findings = result.findings
                analysis.status = "completed"
                analysis.error_message = None
                if result.heatmap_url:
                    analysis.heatmap_storage_key = result.heatmap_url
                else:
                    analysis.heatmap_storage_key = None
                hosted_completed = True

    # If hosted adapter already completed successfully, return early
    # to avoid loading local model weights unnecessarily.
    if hosted_completed:
        await db.commit()
        await db.refresh(analysis)
        await _try_generate_analysis_report(db, scan, analysis)
        return

    # Local model registry check (for non-chest regions, or chest when
    # hosted adapter is unavailable or failed).
    registry = get_model_registry()
    if not region_has_configured_model(region):
        if region == "chest" and hosted_failed:
            analysis.status = "model_unavailable"
            analysis.error_message = (
                "Chest X-ray analysis is unavailable: hosted inference failed "
                "and no local chest model weights are available. Please try "
                "again later."
            )
        else:
            analysis.status = "model_unavailable"
            analysis.error_message = (
                f"Body region '{region}' is identified but no trained "
                f"model weights are configured for this region. Analysis "
                f"cannot proceed."
            )
        await db.commit()
        await db.refresh(analysis)
        return

    try:
        model = await asyncio.to_thread(registry.load, region)
        array = await asyncio.to_thread(
            prepare_scan_array, scan, settings.AI_INPUT_SIZE
        )
        predicted, confidence, values = await asyncio.to_thread(
            model.predict, array
        )

        analysis.model_identifier = model.identifier
        analysis.model_version = model.version
        analysis.predicted_class = predicted
        analysis.confidence = confidence
        analysis.confidence_values = values
        analysis.findings = f"Predicted class: {predicted}"
        analysis.status = "completed"
        analysis.error_message = None

        try:
            analysis.heatmap_storage_key = await asyncio.to_thread(
                generate_gradcam, scan, analysis
            )
        except GradCAMNotAvailableError:
            analysis.heatmap_storage_key = None
    except ModelUnavailableError as exc:
        analysis.status = "model_unavailable"
        analysis.error_message = str(exc)
    except Exception:
        analysis.status = "failed"
        analysis.error_message = "Analysis failed. Please try again later."

    await db.commit()
    await db.refresh(analysis)
    if analysis.status == "completed":
        await _try_generate_analysis_report(db, scan, analysis)


async def _try_generate_analysis_report(
    db: AsyncSession, scan: Scan, analysis: AIAnalysis
) -> None:
    """Best-effort PDF report creation after a completed AI analysis.

    Never fails or modifies the inference result if PDF generation encounters
    an error, and never logs patient data or credentials.
    """
    if analysis.status != "completed" or scan.patient_id is None:
        return
    try:
        from app.api.v1.reports import create_xray_analysis_report_for_analysis

        patient_res = await db.execute(select(User).where(User.id == scan.patient_id))
        patient = patient_res.scalar_one_or_none()
        if patient is None:
            return
        await create_xray_analysis_report_for_analysis(
            db, patient, analysis, scan=scan, skip_if_exists=True
        )
    except Exception as exc:
        logger.warning(
            "Automatic X-ray PDF report generation failed: %s",
            type(exc).__name__,
        )


async def _ensure_analysis(
    db: AsyncSession, scan: Scan
) -> AIAnalysis:
    result = await db.execute(select(AIAnalysis).where(AIAnalysis.scan_id == scan.id))
    analysis = result.scalar_one_or_none()
    if analysis is None:
        owner_id = scan.patient_id or scan.uploaded_by_id
        analysis = AIAnalysis(
            scan_id=scan.id,
            patient_id=owner_id,
            status="pending",
        )
        db.add(analysis)
        await db.commit()
        await db.refresh(analysis)
    elif analysis.status == "completed":
        return analysis
    else:
        _reset_result(analysis)
        await db.commit()

    await _run_analysis(scan, analysis, db)
    return analysis


async def _get_analysis_or_404(
    db: AsyncSession, scan_id: UUID
) -> AIAnalysis:
    result = await db.execute(select(AIAnalysis).where(AIAnalysis.scan_id == scan_id))
    analysis = result.scalar_one_or_none()
    if not analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis not found.",
        )
    return analysis


async def _heatmap_file(
    analysis: AIAnalysis,
    scan: Scan | None = None,
    pathology: str | None = None,
):
    if pathology and pathology.strip():
        canonical = _resolve_gradcam_pathology(pathology, analysis)
        if scan is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Heatmap not available.",
            )
        storage_key = _pathology_heatmap_key(scan, canonical)
    else:
        storage_key = analysis.heatmap_storage_key

    if not storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Heatmap not available.",
        )

    try:
        path = get_storage().path(storage_key)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Heatmap not available.",
        ) from exc

    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Heatmap not available.",
        )

    return FileResponse(path, media_type="image/png")


async def _generate_and_store_gradcam(
    db: AsyncSession,
    scan: Scan,
    requested_pathology: str | None,
    prefix: str,
) -> GradCamResponse:
    analysis = await _get_analysis_or_404(db, scan.id)
    if analysis.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completed AI analysis is required before generating a Grad-CAM heatmap.",
        )

    canonical_pathology = _resolve_gradcam_pathology(requested_pathology, analysis)

    identification = resolve_region_for_analysis(scan.scan_category)
    if identification.status != "provided_category" or identification.region != "chest":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Grad-CAM is currently available only for chest X-ray analyses.",
        )

    adapter = get_hosted_adapter()
    if adapter is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Grad-CAM heatmap generation is unavailable because the hosted "
                "TorchXRayVision inference service is not enabled."
            ),
        )

    storage = get_storage()
    try:
        image_bytes = await asyncio.to_thread(storage.read, scan.storage_key)
    except (FileNotFoundError, StorageError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original scan image file is missing and cannot be analyzed.",
        ) from exc

    original_filename = Path(scan.original_filename).name
    try:
        result = await adapter.infer_gradcam(
            image_bytes, original_filename, canonical_pathology
        )
    except HostedModelAdapterError as exc:
        logger.warning(
            "Hosted Grad-CAM request failed: %s: %s",
            type(exc).__name__,
            _sanitize_hosted_error(exc, (original_filename,)),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_sanitize_hosted_error(exc, (original_filename,)),
        ) from exc

    storage_key = _pathology_heatmap_key(scan, canonical_pathology)
    target_path = storage.path(storage_key)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(target_path.write_bytes, result.image_bytes)

    if (
        analysis.heatmap_storage_key is None
        or (
            analysis.predicted_class
            and canonical_pathology.lower() == analysis.predicted_class.lower()
        )
    ):
        analysis.heatmap_storage_key = storage_key
        await db.commit()
        await db.refresh(analysis)

    stored_score: float | None = result.score
    if stored_score is None and isinstance(analysis.confidence_values, dict):
        raw = analysis.confidence_values.get(canonical_pathology)
        if raw is not None:
            stored_score = float(raw)

    heatmap_url = (
        f"{prefix}/scans/{scan.id}/analysis/heatmap"
        f"?pathology={quote(canonical_pathology, safe='')}"
    )

    return GradCamResponse(
        scanId=str(scan.id),
        pathology=canonical_pathology,
        score=stored_score,
        targetLayer=result.target_layer,
        heatmapUrl=heatmap_url,
        gradCamAvailable=True,
        disclaimer=GRADCAM_DISCLAIMER,
    )


@router.post(
    "/patient/scans/{scan_id}/analysis",
    response_model=AIAnalysisResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def request_patient_analysis(
    scan_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Request (or retrieve) AI analysis for the authenticated patient's scan."""
    scan = await _patient_scan_or_404(db, scan_id, current_user.id)
    async with _analysis_lock:
        analysis = await _ensure_analysis(db, scan)
    return _response(analysis)


@router.get(
    "/patient/scans/{scan_id}/analysis",
    response_model=AIAnalysisResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_patient_analysis(
    scan_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve AI analysis for the authenticated patient's scan."""
    scan = await _patient_scan_or_404(db, scan_id, current_user.id)
    async with _analysis_lock:
        analysis = await _ensure_analysis(db, scan)
    return _response(analysis)


@router.get(
    "/patient/ai-analyses",
    response_model=list[AIAnalysisResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_patient_analyses(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated patient's AI analyses."""
    result = await db.execute(
        select(AIAnalysis)
        .where(AIAnalysis.patient_id == current_user.id)
        .order_by(AIAnalysis.created_at.desc())
    )
    return [_response(analysis) for analysis in result.scalars().all()]


@router.post(
    "/doctor/scans/{scan_id}/analysis",
    response_model=AIAnalysisResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def request_doctor_scan_analysis(
    scan_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Request (or retrieve) AI analysis for a scan belonging to an authorized patient or doctor upload."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)
    async with _analysis_lock:
        analysis = await _ensure_analysis(db, scan)
    return _response(analysis, prefix="/doctor")


@router.get(
    "/doctor/scans/{scan_id}/analysis",
    response_model=AIAnalysisResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_scan_analysis(
    scan_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve (or trigger on first view) AI analysis for an authorized scan."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)
    async with _analysis_lock:
        analysis = await _ensure_analysis(db, scan)
    return _response(analysis, prefix="/doctor")


@router.get(
    "/doctor/ai-analyses",
    response_model=list[AIAnalysisResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def list_doctor_analyses(
    patientId: UUID = Query(...),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List AI analyses for a patient the doctor is authorized to treat."""
    patient = await _get_patient_or_404(db, patientId)
    if not await _doctor_can_access_patient(db, current_user.id, patient.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this patient's AI analyses.",
        )
    result = await db.execute(
        select(AIAnalysis)
        .where(AIAnalysis.patient_id == patient.id)
        .order_by(AIAnalysis.created_at.desc())
    )
    return [_response(analysis, prefix="/doctor") for analysis in result.scalars().all()]


@router.post(
    "/patient/scans/{scan_id}/analysis/gradcam",
    response_model=GradCamResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def generate_patient_gradcam(
    scan_id: UUID,
    payload: GradCamRequest | None = None,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Generate (or regenerate) a genuine Grad-CAM heatmap for the patient's scan."""
    scan = await _patient_scan_or_404(db, scan_id, current_user.id)
    requested = payload.pathology if payload else None
    return await _generate_and_store_gradcam(db, scan, requested, prefix="/patient")


@router.post(
    "/doctor/scans/{scan_id}/analysis/gradcam",
    response_model=GradCamResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def generate_doctor_gradcam(
    scan_id: UUID,
    payload: GradCamRequest | None = None,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Generate (or regenerate) a genuine Grad-CAM heatmap for an authorized scan."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)
    requested = payload.pathology if payload else None
    return await _generate_and_store_gradcam(db, scan, requested, prefix="/doctor")


@router.get(
    "/patient/scans/{scan_id}/analysis/heatmap",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def view_patient_analysis_heatmap(
    scan_id: UUID,
    pathology: str | None = Query(default=None),
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Securely view an analysis heatmap when one has been generated."""
    scan = await _patient_scan_or_404(db, scan_id, current_user.id)
    analysis = await _get_analysis_or_404(db, scan.id)
    return await _heatmap_file(analysis, scan=scan, pathology=pathology)


@router.get(
    "/doctor/scans/{scan_id}/analysis/heatmap",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def view_doctor_analysis_heatmap(
    scan_id: UUID,
    pathology: str | None = Query(default=None),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Securely view an authorized analysis heatmap when one has been generated."""
    scan = await _doctor_scan_or_404(db, scan_id, current_user.id)
    analysis = await _get_analysis_or_404(db, scan.id)
    return await _heatmap_file(analysis, scan=scan, pathology=pathology)