import io
from app.services.ocr import extract_text, ocr_engine_info

# Test PDF extraction directly
pdf_data = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 1 0 R >>\nendobj\nxref\n0 2\n0000000000 65535 f \n0000000010 00000 n  \n0000000060 00000 n  \ntrailer\n<< /Size 2 /Root 1 0 R >>\nstartxref\n120\n%%EOF"

info = ocr_engine_info()
print(f"OCR engine available: {info.available}")
if info.available:
    try:
        text, page_count, engine, version = extract_text(pdf_data, "pdf", 10)
        print(f"Text: {text[:100]}...")
        print(f"Page count: {page_count}")
        print(f"Engine: {engine}")
        print(f"Version: {version}")
    except Exception as e:
        print(f"Error: {e}")
else:
    print("OCR engine not available")