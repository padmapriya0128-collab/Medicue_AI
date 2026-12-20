import io
from app.services.ocr import extract_text, ocr_engine_info

# Test PDF extraction with real text
pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 1 0 R >>\nendobj\nxref\n0 2\n0000000000 65535 f \n0000000010 00000 n  \ntrailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n120\n%%EOF"

# Also test with a PNG image that contains text
from PIL import Image
import io

# Create a simple image with text
img = Image.new("RGB", (200, 100), color="white")
draw = ImageDraw.Draw(img)
draw.text((10, 30), "Hello World", fill="black")
img_byte_arr = io.BytesIO()
img.save(img_byte_arr, format='PNG')
img_bytes = img_byte_arr.getvalue()

# Test tesseract availability
info = ocr_engine_info()
print(f"OCR engine available: {info.available}")
if info.available:
    print(f"Engine: {info.engine}, Version: {info.version}")

# Test image OCR
try:
    text, page_count, engine, version = extract_text(img_bytes, "png", 10)
    print(f"Image OCR - Text: '{text[:50]}...', Pages: {page_count}")
except Exception as e:
    print(f"Image OCR error: {e}")

# Test PDF OCR (may fail if no text extraction)
try:
    text, page_count, engine, version = extract_text(pdf_bytes, "pdf", 10)
    print(f"PDF OCR - Text: '{text[:50]}...', Pages: {page_count}")
except Exception as e:
    print(f"PDF OCR error: {e}")