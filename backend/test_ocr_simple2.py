import hashlib
import io
import shutil
from dataclasses import dataclass
from typing import Optional

from PIL import Image

# Mock settings for testing
class MockSettings:
    MAX_OCR_SIZE_MB = 10
    OCR_MAX_PAGES = 10
    OCR_LANGUAGE = "eng"

settings = MockSettings()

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

def ocr_engine_info():
    # Mock availability - assume tesseract is available since we installed it
    return OcrEngineInfo(
        available=True,
        engine="tesseract",
        version="5.5.3",
    )

def _load_pillow_image(data: bytes, file_format: str) -> "Image.Image":
    if file_format == "dcm":
        raise OcrError("DICOM pixel data is not treated as document text.")
    if file_format == "pdf":
        raise OcrError("PDF text extraction is handled separately; this function should not be called for PDF.")
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        return image.convert("RGB")

def extract_text(data: bytes, file_format: str, page_limit: int) -> tuple[str, int, str, str]:
    info = ocr_engine_info()
    if not info.available:
        raise OcrUnavailableError(info.reason or "OCR engine not configured.")

    if file_format == "pdf":
        # Simplified PDF handling - assume 1 page for test
        import fitz
        doc = fitz.open(stream=data)
        page_count = doc.page_count
        if page_count == 0:
            raise OcrError("PDF contains no pages.")
        if page_count > page_limit:
            raise OcrError(f"PDF exceeds OCR_MAX_PAGES limit of {page_limit} pages.")
        full_text = ""
        for page_number in range(page_count):
            page = doc.load_page(page_number)
            pix = page.get_pixmap(dpi=300)
            img_bytes = pix.tobytes()
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            import pytesseract
            config = f"--psm 3 -l {settings.OCR_LANGUAGE or 'eng'}"
            page_text = pytesseract.image_to_string(img, config=config)
            full_text += page_text + "\n"
        return full_text.strip(), page_count, info.engine or "tesseract", str(pytesseract.get_tesseract_version()) if hasattr(pytesseract, "get_tesseract_version") else "unknown"

    # Existing image handling
    image = _load_pillow_image(data, file_format)
    if image.width > 4000 or image.height > 4000:
        image.thumbnail((4000, 4000))

    import pytesseract
    config = f"--psm 3 -l {settings.OCR_LANGUAGE or 'eng'}"
    text = pytesseract.image_to_string(image, config=config)
    text = (text or "").strip()

    version = None
    try:
        version = str(pytesseract.get_tesseract_version())
    except Exception:
        pass

    return text, 1, info.engine or "tesseract", version or "unknown"

# Test with the PDF bytes
pdf_data = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 1 0 R >>\nendobj\nxref\n0 2\n0000000000 65535 f \n0000000010 00000 n  \n0000000060 00000 n  \ntrailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n120\n%%EOF"

text, page_count, engine, version = extract_text(pdf_data, "pdf", 10)
print(f"Text: {text[:100]}...")
print(f"Page count: {page_count}")
print(f"Engine: {engine}")
print(f"Version: {version}")