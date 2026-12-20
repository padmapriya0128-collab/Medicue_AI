import hashlib
import io
import os
import shutil
from dataclasses import dataclass
from typing import Optional

from PIL import Image

# Try importing PyMuPDF for PDF support; if not available, mark PDF as unsupported
try:
    import fitz  # PyMuPDF
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False

from app.core.config import settings
from app.services.storage import get_storage


class OcrUnavailableError(RuntimeError):
    pass


class OcrError(RuntimeError):
    pass


@dataclass
class OcrEngineInfo:
    available: bool
    engine: Optional[str] = None
    version: Optional[str] = None
    reason: Optional[str] = None


def _configure_tesseract() -> None:
    cmd = settings.TESSERACT_CMD.strip()
    if cmd and os.path.isfile(cmd):
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = cmd


def ocr_engine_info() -> OcrEngineInfo:
    """Report whether a local OCR engine is available, without downloading anything."""
    _configure_tesseract()
    if not PDF_SUPPORT and not shutil.which("tesseract"):
        return OcrEngineInfo(
            available=False,
            reason="PDF support requires PyMuPDF and tesseract executable.",
        )
    if shutil.which("tesseract") is None:
        return OcrEngineInfo(
            available=False,
            reason="tesseract executable not found on PATH.",
        )
    try:
        import pytesseract  # type: ignore

        version = pytesseract.get_tesseract_version()
        return OcrEngineInfo(
            available=True,
            engine="tesseract",
            version=str(version),
        )
    except Exception as exc:  # pragma: no cover - depends on environment
        return OcrEngineInfo(
            available=False,
            engine="tesseract",
            reason=f"pytesseract unavailable: {type(exc).__name__}.",
        )


def _load_pillow_image(data: bytes, file_format: str) -> "Image.Image":
    if file_format == "dcm":
        raise OcrError("DICOM pixel data is not treated as document text.")
    if file_format == "pdf":
        raise OcrError("PDF is not supported by the image loader. Use the OCR endpoint for PDFs.")
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        return image.convert("RGB")


def extract_text(data: bytes, file_format: str, page_limit: int) -> tuple[str, int, str, str]:
    """Extract text from a document image.

    Returns (text, page_count, engine, engine_version). Raises OcrUnavailableError
    when no local OCR engine is configured, or OcrError on bad input.
    Original data is never modified.
    """
    info = ocr_engine_info()
    if not info.available:
        raise OcrUnavailableError(info.reason or "OCR engine not configured.")

    if file_format == "pdf":
        if not PDF_SUPPORT:
            raise OcrError("PDF support is not available. Install pymupdf and tesseract.")
        try:
            doc = fitz.open(stream=data)
        except Exception as exc:
            raise OcrError(f"Failed to open PDF: {type(exc).__name__}. Reason: {exc}") from exc
        if doc.page_count == 0:
            raise OcrError("PDF contains no pages.")
        if doc.page_count > page_limit:
            raise OcrError(f"PDF exceeds OCR_MAX_PAGES limit of {page_limit} pages.")
        full_text = ""
        page_count = doc.page_count
        for page_number in range(page_count):
            page = doc.load_page(page_number)
            # Render page to image at 300 DPI for good OCR quality
            pix = page.get_pixmap(dpi=300)
            img_bytes = pix.tobytes()
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            import pytesseract
            config = f"--psm 3 -l {settings.OCR_LANGUAGE or 'eng'}"
            page_text = pytesseract.image_to_string(img, config=config)
            full_text += page_text + "\n"
        text = full_text.strip()
        version = None
        try:
            version = str(pytesseract.get_tesseract_version())
        except Exception:
            pass
        return text, page_count, info.engine or "tesseract", version or "unknown"

    # Existing image handling
    image = _load_pillow_image(data, file_format)
    if image.width > 4000 or image.height > 4000:
        image.thumbnail((4000, 4000))

    import pytesseract
    config = f"--psm 3 -l {settings.OCR_LANGUAGE or 'eng'}"
    text = pytesseract.image_to_string(image, config=config)
    text = (text or "").strip()

    if not text:
        raise OcrError("No text found in document.")

    version = None
    try:
        version = str(pytesseract.get_tesseract_version())
    except Exception:
        pass

    return text, 1, info.engine or "tesseract", version or "unknown"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ocr_config_available() -> bool:
    return ocr_engine_info().available