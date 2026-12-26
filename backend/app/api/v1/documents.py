import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_role
from app.api.v1.medical_records import _doctor_can_access_patient, _get_patient_or_404
from app.core.config import settings
from app.core.database import get_db
from app.models.user import (
    MedicalDocument,
    OcrResult,
    Scan,
    User,
)
from app.schemas.auth import (
    ErrorResponse,
    MedicalDocumentCreateRequest,
    MedicalDocumentResponse,
    OcrProcessRequest,
    OcrResultResponse,
)
from app.services.ocr import (
    OcrError,
    OcrUnavailableError,
    extract_text,
    ocr_config_available,
    ocr_engine_info,
    sha256_hex,
)
from app.services.storage import StorageError, get_storage


router = APIRouter()


DOCUMENT_TYPES = ("lab_report", "prescription", "consultation_summary", "other")
DOCUMENT_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def _document_to_response(document: MedicalDocument) -> MedicalDocumentResponse:
    return MedicalDocumentResponse(
        id=str(document.id),
        title=document.title,
        documentType=document.document_type,
        category=document.category,
        originalFilename=document.original_filename,
        fileFormat=document.file_format,
        mimeType=document.mime_type,
        fileSizeBytes=document.file_size_bytes,
        pageCount=document.page_count,
        processingStatus=document.processing_status,
        uploadedAt=document.created_at.isoformat(),
        ocrStatus=None,
        ocrAvailable=False,
    )


def _ocr_to_response(result: OcrResult) -> OcrResultResponse:
    return OcrResultResponse(
        id=str(result.id),
        documentId=str(result.document_id),
        scanId=str(result.scan_id) if result.scan_id else None,
        status=result.status,
        engine=result.engine,
        engineVersion=result.engine_version,
        extractedText=result.extracted_text,
        pageCount=result.page_count,
        processedAt=result.processed_at.isoformat() if result.processed_at else None,
        retryCount=result.retry_count,
        errorMessage=result.error_message,
        available=bool(result.extracted_text),
    )


async def _document_or_404(
    db: AsyncSession, document_id: UUID, patient_id: UUID
) -> MedicalDocument:
    result = await db.execute(
        select(MedicalDocument)
        .options(selectinload(MedicalDocument.ocr_results))
        .where(
            MedicalDocument.id == document_id,
            MedicalDocument.patient_id == patient_id,
        )
    )
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical document not found.",
        )
    return document


async def _doctor_document_or_404(
    db: AsyncSession, document_id: UUID, doctor_id: UUID
) -> MedicalDocument:
    result = await db.execute(
        select(MedicalDocument)
        .options(selectinload(MedicalDocument.ocr_results))
        .where(MedicalDocument.id == document_id)
    )
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medical document not found.",
        )
    if not await _doctor_can_access_patient(db, doctor_id, document.patient_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this document.",
        )
    return document


def _storage_bytes(document: MedicalDocument) -> bytes:
    try:
        return get_storage().read(document.storage_key)
    except (FileNotFoundError, StorageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file is unavailable.",
        ) from exc


def _validate_upload(file: UploadFile, data: bytes) -> None:
    max_bytes = settings.MAX_OCR_SIZE_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded file exceeds the maximum allowed size.",
        )
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    raw_name = (file.filename or "document").replace("\\", "/")
    original_filename = Path(raw_name).name[:255] or "document"
    extension = Path(original_filename).suffix.lower()
    if extension not in DOCUMENT_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file type. Use PDF, PNG or JPEG.",
        )


@router.post(
    "/patient/documents/upload",
    response_model=MedicalDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
    },
)
async def upload_medical_document(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    documentType: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Upload a medical document owned by the authenticated patient."""
    raw_name = (file.filename or "document").replace("\\", "/")
    original_filename = Path(raw_name).name[:255] or "document"
    extension = Path(original_filename).suffix.lower()
    if extension not in DOCUMENT_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file type. Use PDF, PNG or JPEG.",
        )

    data = await file.read(settings.MAX_OCR_SIZE_MB * 1024 * 1024 + 1)
    if len(data) > settings.MAX_OCR_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Uploaded file exceeds the maximum allowed size.",
        )
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    doc_type = (documentType or "other").strip().lower()
    if doc_type not in DOCUMENT_TYPES:
        doc_type = "other"

    storage = get_storage()
    storage_key = storage.save(
        data,
        f"patients/{current_user.id}/documents",
        extension,
    )

    document = MedicalDocument(
        patient_id=current_user.id,
        title=(title or Path(original_filename).stem)[:255] or "Medical document",
        document_type=doc_type,
        category=(category or "").strip()[:100] or None,
        original_filename=original_filename,
        storage_key=storage_key,
        file_format=extension.lstrip("."),
        mime_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(data),
        processing_status="pending",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    return _document_to_response(document)


@router.get(
    "/patient/documents",
    response_model=list[MedicalDocumentResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
async def list_patient_documents(
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """List the authenticated patient's medical documents."""
    result = await db.execute(
        select(MedicalDocument)
        .options(selectinload(MedicalDocument.ocr_results))
        .where(MedicalDocument.patient_id == current_user.id)
        .order_by(MedicalDocument.created_at.desc())
    )
    return [_document_to_response(doc) for doc in result.scalars().all()]


@router.get(
    "/patient/documents/{document_id}",
    response_model=MedicalDocumentResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_patient_document(
    document_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve one of the authenticated patient's medical documents."""
    return _document_to_response(
        await _document_or_404(db, document_id, current_user.id)
    )


@router.get(
    "/patient/documents/{document_id}/download",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def download_patient_document(
    document_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Download the original document owned by the authenticated patient."""
    document = await _document_or_404(db, document_id, current_user.id)
    data = _storage_bytes(document)
    safe_name = (document.original_filename or "document").replace('"', "")
    return Response(
        content=data,
        media_type=document.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.post(
    "/patient/documents/{document_id}/ocr",
    response_model=OcrResultResponse,
    responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def request_document_ocr(
    document_id: UUID,
    request: OcrProcessRequest | None = None,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Request OCR extraction for the authenticated patient's document."""
    document = await _document_or_404(db, document_id, current_user.id)
    retry = bool(request and request.retry)

    # Check for any existing OCR result (regardless of status)
    existing_result = None
    if document.ocr_results:
        existing_result = document.ocr_results[-1]

    if existing_result and not retry:
        return _ocr_to_response(existing_result)

    if existing_result:
        # Reuse the existing result row for retry (preserve UNIQUE constraint)
        result = existing_result
        result.status = "pending"
        result.error_message = None
        result.extracted_text = None
        await db.commit()
        await db.refresh(result)
    else:
        result = OcrResult(
            patient_id=current_user.id,
            document_id=document.id,
            status="pending",
            retry_count=0,
        )
        db.add(result)
        await db.commit()
        await db.refresh(result)

    try:
        engine_info = ocr_engine_info()
        if not engine_info.available:
            result.status = "ocr_unavailable"
            result.error_message = engine_info.reason or "OCR engine not configured."
            result.engine = engine_info.engine
            result.engine_version = engine_info.version
            await db.commit()
            await db.refresh(result)
            return _ocr_to_response(result)

        data = get_storage().read(document.storage_key)
        text, page_count, engine, engine_version = extract_text(
            data, document.file_format, settings.OCR_MAX_PAGES
        )

        result.status = "completed"
        result.engine = engine
        result.engine_version = engine_version
        result.extracted_text = text
        result.page_count = page_count
        result.processed_at = datetime.now(timezone.utc)
        result.retry_count += 1
        result.error_message = None
        document.processing_status = "completed"
        document.page_count = page_count
        await db.commit()
        await db.refresh(result)
        return _ocr_to_response(result)
    except OcrUnavailableError as exc:
        result.status = "ocr_unavailable"
        result.error_message = str(exc)
        result.retry_count += 1
        await db.commit()
        await db.refresh(result)
        return _ocr_to_response(result)
    except (OcrError, Exception) as exc:
        result.status = "failed"
        result.error_message = (
            str(exc) if isinstance(exc, OcrError) else "OCR processing failed."
        )
        result.retry_count += 1
        await db.commit()
        await db.refresh(result)
        return _ocr_to_response(result)


@router.get(
    "/patient/documents/{document_id}/ocr",
    response_model=OcrResultResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_document_ocr(
    document_id: UUID,
    current_user: User = Depends(require_role(["patient"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve OCR status and extracted text for the authenticated patient's document."""
    document = await _document_or_404(db, document_id, current_user.id)
    if not document.ocr_results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OCR result not found.",
        )
    return _ocr_to_response(document.ocr_results[0])


@router.get(
    "/doctor/documents",
    response_model=list[MedicalDocumentResponse],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def list_doctor_documents(
    patientId: UUID = Query(...),
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """List medical documents for a patient the doctor is authorized to treat."""
    patient = await _get_patient_or_404(db, patientId)
    if not await _doctor_can_access_patient(db, current_user.id, patient.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this patient's documents.",
        )
    result = await db.execute(
        select(MedicalDocument)
        .options(selectinload(MedicalDocument.ocr_results))
        .where(MedicalDocument.patient_id == patient.id)
        .order_by(MedicalDocument.created_at.desc())
    )
    return [_document_to_response(doc) for doc in result.scalars().all()]


@router.get(
    "/doctor/documents/{document_id}",
    response_model=MedicalDocumentResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_document(
    document_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve a medical document for an authorized patient."""
    return _document_to_response(
        await _doctor_document_or_404(db, document_id, current_user.id)
    )


@router.get(
    "/doctor/documents/{document_id}/download",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def download_doctor_document(
    document_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Download the original document for an authorized patient."""
    document = await _doctor_document_or_404(db, document_id, current_user.id)
    data = _storage_bytes(document)
    safe_name = (document.original_filename or "document").replace('"', "")
    return Response(
        content=data,
        media_type=document.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get(
    "/doctor/documents/{document_id}/ocr",
    response_model=OcrResultResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_doctor_document_ocr(
    document_id: UUID,
    current_user: User = Depends(require_role(["doctor"])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve OCR status and extracted text for an authorized patient's document."""
    document = await _doctor_document_or_404(db, document_id, current_user.id)
    if not document.ocr_results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OCR result not found.",
        )
    return _ocr_to_response(document.ocr_results[0])


@router.get(
    "/ocr/engine",
    responses={
        200: {"model": dict},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
    },
)
async def ocr_engine_status(
    current_user: User = Depends(require_role(["patient", "doctor"])),
):
    """Report whether the local OCR engine is available to authenticated users."""
    info = ocr_engine_info()
    return {
        "available": info.available,
        "engine": info.engine,
        "version": info.version,
        "reason": info.reason,
    }