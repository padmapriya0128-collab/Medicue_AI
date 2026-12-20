import io
from app.services.ocr import extract_text

# Test PDF extraction
pdf_data = Path("C:\\Users\saniya\\Downloads\\Medicue_AI-main\\Medicue_AI-main\\backend\\test_pdf.pdf").read_bytes()
text, page_count, engine, version = extract_text(pdf_data, "pdf", 10)  # 10 page limit
print(f"Text: {text[:200]}...")
print(f"Page count: {page_count}")
print(f"Engine: {engine}")
print(f"Version: {version}")