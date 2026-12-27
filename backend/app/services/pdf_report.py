import io
from datetime import datetime, timezone
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    HRFlowable,
    PageBreak,
    Table,
    TableStyle,
)

from app.core.config import settings
from app.models.user import User, MedicalDocument, OcrResult, GeneratedReport, AIAnalysis


def _safe_para(text: str) -> str:
    """Escape XML special characters for ReportLab Paragraph and preserve line breaks."""
    return escape(str(text)).replace("\n", "<br/>")


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="MedicueTitle",
            fontName="Helvetica-Bold",
            fontSize=16,
            spaceAfter=6,
            textColor="#123B70",
        )
    )
    styles.add(
        ParagraphStyle(
            name="MedicueHeading",
            fontName="Helvetica-Bold",
            fontSize=12,
            spaceBefore=12,
            spaceAfter=4,
            textColor="#25364A",
        )
    )
    styles.add(
        ParagraphStyle(
            name="MedicueBody",
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            spaceAfter=5,
        )
    )
    styles.add(
        ParagraphStyle(
            name="MedicueSmall",
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=10,
            textColor="#555555",
            spaceAfter=4,
        )
    )
    return styles


def _header_footer(canvas, doc, title: str):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor("#555555")
    canvas.drawString(0.75 * inch, 0.5 * inch, f"MediCue AI - {title}")
    canvas.drawRightString(
        letter[0] - 0.75 * inch,
        0.5 * inch,
        f"Page {doc.page}",
    )
    canvas.restoreState()


def build_pdf(
    *,
    patient: User,
    report_type: str,
    title: str,
    sections: list[tuple[str, list[str]]],
    disclaimer: str,
    extra_note: Optional[str] = None,
    tables: Optional[list[tuple[str, list[list[str]]]]] = None,
) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        title=title,
        author="MediCue AI",
    )

    styles = _styles()
    flow = []

    flow.append(Paragraph(_safe_para(title), styles["MedicueTitle"]))
    flow.append(HRFlowable(width="100%", thickness=1, spaceAfter=8))
    flow.append(
        Paragraph(
            _safe_para(f"Patient: {patient.full_name} (ID: {patient.id})"),
            styles["MedicueBody"],
        )
    )
    flow.append(
        Paragraph(
            _safe_para(f"Generated: {datetime.now(timezone.utc).isoformat()} UTC"),
            styles["MedicueSmall"],
        )
    )
    flow.append(Spacer(1, 10))

    for heading, paragraphs in sections:
        flow.append(Paragraph(_safe_para(heading), styles["MedicueHeading"]))
        for text in paragraphs:
            flow.append(Paragraph(_safe_para(text), styles["MedicueBody"]))
        flow.append(Spacer(1, 6))

    if tables:
        for heading, rows in tables:
            if not rows:
                continue
            flow.append(Paragraph(_safe_para(heading), styles["MedicueHeading"]))
            table = Table(rows, repeatRows=1, hAlign="LEFT")
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123B70")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FA")]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            flow.append(table)
            flow.append(Spacer(1, 8))

    if extra_note:
        flow.append(Paragraph(_safe_para(extra_note), styles["MedicueSmall"]))

    flow.append(Spacer(1, 12))
    flow.append(HRFlowable(width="100%", thickness=1, spaceAfter=6))
    flow.append(Paragraph(_safe_para(disclaimer), styles["MedicueSmall"]))

    doc.build(flow, onFirstPage=lambda c, d: _header_footer(c, d, title),
              onLaterPages=lambda c, d: _header_footer(c, d, title))
    return buffer.getvalue()


MEDICAL_DISCLAIMER = (
    "This report was generated by MediCue AI for informational purposes only. "
    "It is not a medical diagnosis, does not constitute medical advice, and is not a "
    "substitute for evaluation by a qualified healthcare professional. "
    "OCR-extracted text is machine-generated and may be inaccurate. "
    "AI-generated findings are preliminary and non-diagnostic."
)