"""Professional PDF report generator using ReportLab."""
from __future__ import annotations

import io
import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from core.models import AuditResult, Severity


# Brand colours — Carbon Fiber palette
BRAND_DARK = colors.HexColor("#0A0C12")
BRAND_PANEL = colors.HexColor("#12121A")
BRAND_BORDER = colors.HexColor("#2A2A3E")
BRAND_TEXT = colors.HexColor("#E8EEFF")
BRAND_MUTED = colors.HexColor("#7B8EC8")
BRAND_GOLD = colors.HexColor("#D4AF37")
SEV_PASS = colors.HexColor("#22C55E")
SEV_WARN = colors.HexColor("#F59E0B")
SEV_FAIL = colors.HexColor("#EF4444")
SEV_INFO = colors.HexColor("#7B8EC8")


def _severity_color(severity: Severity):
    return {
        "PASSED": SEV_PASS,
        "WARNING": SEV_WARN,
        "FAILURE": SEV_FAIL,
        "INFO": SEV_INFO,
    }.get(severity, SEV_INFO)


def _build_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "TitleX",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=26,
            textColor=BRAND_TEXT,
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "SubX",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            textColor=BRAND_MUTED,
            spaceAfter=18,
        ),
        "h2": ParagraphStyle(
            "H2X",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=14,
            textColor=BRAND_GOLD,
            spaceBefore=14,
            spaceAfter=8,
        ),
        "body": ParagraphStyle(
            "BodyX",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            textColor=BRAND_TEXT,
            leading=14,
            spaceAfter=6,
        ),
        "small": ParagraphStyle(
            "SmallX",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            textColor=BRAND_MUTED,
            leading=11,
        ),
    }


def generate_pdf_report(audit: AuditResult, output_path: str | None = None) -> bytes:
    """
    Build a multi-page PDF compliance report.
    Returns the raw PDF bytes (and optionally writes to output_path).
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title="VeraCore AI — DFM Audit Report",
        author="VeraCore AI",
    )

    styles = _build_styles()
    story = []

    # ── Header ───────────────────────────────────────────────────────────────
    story.append(Paragraph("VeraCore AI — DFM Audit Report", styles["title"]))
    story.append(Paragraph(
        f"Project: <b>{audit.project_name}</b> &nbsp;·&nbsp; Manufacturer: <b>{audit.manufacturer}</b><br/>"
        f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
        styles["subtitle"],
    ))

    # ── Verdict box ──────────────────────────────────────────────────────────
    verdict_color = _severity_color(audit.overall_status)
    verdict_label = {
        "PASSED": "READY FOR MANUFACTURING",
        "WARNING": "MANUAL REVIEW RECOMMENDED",
        "FAILURE": "VIOLATIONS DETECTED — DO NOT MANUFACTURE",
    }.get(audit.overall_status, audit.overall_status)

    verdict_table = Table(
        [[
            Paragraph(
                f'<font color="white" size="20"><b>{audit.overall_status}</b></font><br/>'
                f'<font color="white" size="11">{verdict_label}</font>',
                styles["body"],
            ),
            Paragraph(
                f'<font color="white" size="36"><b>{audit.score}</b></font>'
                f'<font color="white" size="11"> / 100</font><br/>'
                f'<font color="white" size="9">MANUFACTURABILITY SCORE</font>',
                styles["body"],
            ),
        ]],
        colWidths=[3.6 * inch, 3.6 * inch],
    )
    verdict_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), verdict_color),
        ("BACKGROUND", (1, 0), (1, 0), BRAND_DARK),
        ("BOX", (0, 0), (-1, -1), 1, BRAND_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 18),
        ("RIGHTPADDING", (0, 0), (-1, -1), 18),
        ("TOPPADDING", (0, 0), (-1, -1), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
    ]))
    story.append(verdict_table)
    story.append(Spacer(1, 16))

    # ── Metrics grid ─────────────────────────────────────────────────────────
    story.append(Paragraph("Project Metrics", styles["h2"]))
    m = audit.metrics
    metric_rows = [[
        Paragraph(f'<b>{m.get("board_width_mm", 0):.2f} × {m.get("board_height_mm", 0):.2f} mm</b><br/>'
                  '<font color="#7B8EC8" size="8">BOARD DIMENSIONS</font>', styles["small"]),
        Paragraph(f'<b>{m.get("board_area_cm2", 0):.2f} cm²</b><br/>'
                  '<font color="#7B8EC8" size="8">SURFACE AREA</font>', styles["small"]),
        Paragraph(f'<b>{m.get("layer_count", 0)}</b><br/>'
                  '<font color="#7B8EC8" size="8">COPPER LAYERS</font>', styles["small"]),
        Paragraph(f'<b>{m.get("total_holes", 0):,}</b><br/>'
                  '<font color="#7B8EC8" size="8">DRILLED HOLES</font>', styles["small"]),
    ], [
        Paragraph(f'<b>{m.get("total_apertures", 0)}</b><br/>'
                  '<font color="#7B8EC8" size="8">APERTURES</font>', styles["small"]),
        Paragraph(f'<b>{m.get("total_tokens", 0):,}</b><br/>'
                  '<font color="#7B8EC8" size="8">DESIGN TOKENS</font>', styles["small"]),
        Paragraph(f'<b>${m.get("estimated_cost_usd", 0):.2f}</b><br/>'
                  '<font color="#7B8EC8" size="8">EST. COST (QTY 5)</font>', styles["small"]),
        Paragraph(f'<b>{len(audit.layers)}</b><br/>'
                  '<font color="#7B8EC8" size="8">FILES UPLOADED</font>', styles["small"]),
    ]]
    metric_table = Table(metric_rows, colWidths=[1.8 * inch] * 4)
    metric_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BRAND_PANEL),
        ("BOX", (0, 0), (-1, -1), 0.5, BRAND_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BRAND_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(metric_table)

    # ── Layer summary ────────────────────────────────────────────────────────
    story.append(Paragraph("Layer Inventory", styles["h2"]))
    header = ["Filename", "Layer Type", "Size (KB)", "Apertures", "Holes"]
    layer_data: list[list] = [header]
    for l in audit.layers:
        layer_data.append([
            l.filename,
            l.layer_type.value,
            f"{l.file_size_kb:.1f}",
            str(len(l.apertures)),
            str(l.hole_count),
        ])
    layer_table = Table(layer_data, colWidths=[2.6 * inch, 1.8 * inch, 0.9 * inch, 0.9 * inch, 0.9 * inch])
    layer_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_GOLD),
        ("TEXTCOLOR", (0, 0), (-1, 0), BRAND_DARK),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BACKGROUND", (0, 1), (-1, -1), BRAND_PANEL),
        ("TEXTCOLOR", (0, 1), (-1, -1), BRAND_TEXT),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, BRAND_BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(layer_table)

    story.append(PageBreak())

    # ── Violation details ────────────────────────────────────────────────────
    story.append(Paragraph("Compliance Findings", styles["h2"]))

    # Group: failures first, then warnings, then passes, then info
    grouped = (
        ("Critical Failures", audit.failures, SEV_FAIL),
        ("Warnings", audit.warnings, SEV_WARN),
        ("Passed Checks", audit.passes, SEV_PASS),
    )

    for section_name, items, color in grouped:
        if not items:
            continue
        # ReportLab Paragraph color must be a valid hex string with leading '#'
        hex_color = "#" + color.hexval()[2:]
        story.append(Paragraph(
            f'<font color="{hex_color}"><b>■</b></font> '
            f'<b>{section_name} ({len(items)})</b>',
            styles["body"],
        ))
        story.append(Spacer(1, 4))

        rows = [["ID", "Rule", "Layer", "Measured", "Required"]]
        for v in items:
            rows.append([
                v.rule_id,
                v.rule_name,
                v.layer or "—",
                v.measured or "—",
                v.required or "—",
            ])
        table = Table(rows, colWidths=[0.7 * inch, 2.0 * inch, 1.5 * inch, 1.5 * inch, 1.5 * inch])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), color),
            ("TEXTCOLOR", (0, 0), (-1, 0), BRAND_DARK),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BACKGROUND", (0, 1), (-1, -1), BRAND_PANEL),
            ("TEXTCOLOR", (0, 1), (-1, -1), BRAND_TEXT),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, BRAND_BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(table)
        story.append(Spacer(1, 6))

        for v in items:
            txt = f'<b>[{v.rule_id}] {v.rule_name}</b><br/>{v.message}'
            if v.fix_suggestion:
                txt += f'<br/><font color="#D4AF37"><b>FIX:</b></font> {v.fix_suggestion}'
            story.append(Paragraph(txt, styles["body"]))
        story.append(Spacer(1, 12))

    # ── Footer note ──────────────────────────────────────────────────────────
    story.append(Spacer(1, 20))
    story.append(Paragraph(
        "VeraCore AI is an automated DFM screening tool. Results are based on the "
        "manufacturer's published capability sheet and do not replace a final CAM "
        "review by your fabrication house. Estimated costs are order-of-magnitude only.",
        styles["small"],
    ))

    # Build with dark page background
    def _draw_page_bg(canvas_obj, doc_obj):
        canvas_obj.saveState()
        canvas_obj.setFillColor(BRAND_DARK)
        canvas_obj.rect(0, 0, doc_obj.pagesize[0], doc_obj.pagesize[1], fill=1, stroke=0)
        # Footer
        canvas_obj.setFillColor(BRAND_MUTED)
        canvas_obj.setFont("Helvetica", 8)
        canvas_obj.drawString(
            0.6 * inch, 0.35 * inch,
            f"VeraCore AI v2.0  ·  Hardware Sentinel  ·  Page {doc_obj.page}",
        )
        canvas_obj.drawRightString(
            doc_obj.pagesize[0] - 0.6 * inch, 0.35 * inch,
            f"Generated {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
        )
        canvas_obj.restoreState()

    doc.build(story, onFirstPage=_draw_page_bg, onLaterPages=_draw_page_bg)
    pdf_bytes = buf.getvalue()
    buf.close()

    if output_path:
        with open(output_path, "wb") as fh:
            fh.write(pdf_bytes)

    return pdf_bytes




