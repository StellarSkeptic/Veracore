"""Composite board renderer with solid polygon pour and vector overlays — Production Grade.

Translates custom parsed copper regions, traces, holes, and DFM findings into clean images.
"""
from __future__ import annotations

import os
from typing import Optional
from PIL import Image, ImageDraw, ImageFont

from .models import AuditResult, LayerData, LayerType, Violation

# Transparent overlays with Alpha channels for professional dark-theme stack visibility
LAYER_COLORS: dict[LayerType, tuple[int, int, int, int]] = {
    LayerType.TOP_COPPER:        (225, 112, 85,  180),  # Bright Coral Copper
    LayerType.BOTTOM_COPPER:     (9,   132, 227, 140),  # Deep Electric Blue
    LayerType.BOARD_OUTLINE:     (255, 255, 255, 255),  # Pure White Outline
    LayerType.DRILL:             (253, 203, 110, 255),  # Amber Drill Holes
    LayerType.TOP_SILKSCREEN:    (245, 246, 250, 200),  # Crisp White Legend
    LayerType.BOTTOM_SILKSCREEN: (220, 221, 225, 160),
    LayerType.UNKNOWN:           (127, 143, 166, 120),
}


def _load_font(size: int) -> ImageFont.ImageFont:
    """Safely initializes system font allocations with native fallbacks."""
    try:
        return ImageFont.truetype("Arial.ttf", size)
    except IOError:
        return ImageFont.load_default()


def render_board_composite(audit: AuditResult, width: int = 800) -> Optional[Image.Image]:
    """
    Renders high-fidelity custom vector elements including lines, 
    arcs, circles, and filled copper region pours onto a dark workspace canvas.
    """
    # 1. Gather master spatial telemetry
    w_mm = audit.metrics.get("board_width_mm", 0.0)
    h_mm = audit.metrics.get("board_height_mm", 0.0)
    
    if w_mm <= 0.0 or h_mm <= 0.0:
        return None

    # Calculate padding bounds and strict scale factors
    padding_px = 40
    drawable_w = width - (padding_px * 2)
    scale = drawable_w / w_mm
    height = int(h_mm * scale) + (padding_px * 2)

    # Base workspace plate (Carbon-fiber dark background)
    img = Image.new("RGBA", (width, height), (17, 19, 23, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    # Trace spatial coordinate transformers
    def to_canvas(x_mm: float, y_mm: float) -> tuple[float, float]:
        # Extract relative offsets from calculated layer minimums
        min_x = min([l.bounds.min_x for l in audit.layers if l.bounds], default=0.0)
        min_y = min([l.bounds.min_y for l in audit.layers if l.bounds], default=0.0)
        
        cx = padding_px + ((x_mm - min_x) * scale)
        # Flip Y-axis coordinates to preserve CAD layout alignment orientations
        cy = height - padding_px - ((y_mm - min_y) * scale)
        return cx, cy

    # 2. Sequential Layer Stack Overlay Compositor Loop
    stack_order = [
        LayerType.UNKNOWN,
        LayerType.BOTTOM_COPPER,
        LayerType.TOP_COPPER,
        LayerType.BOARD_OUTLINE,
        LayerType.DRILL
    ]

    for layer_target in stack_order:
        target_layers = [l for l in audit.layers if l.layer_type == layer_target]
        for layer in target_layers:
            color = LAYER_COLORS.get(layer.layer_type, (150, 150, 150, 100))
            geo = getattr(layer, "geometry", None)

            # Draw solid polygon copper region pours (G36/G37)
            if geo and getattr(geo, "regions", None):
                for region in geo.regions:
                    if len(region.vertices) >= 3:
                        pts = [to_canvas(pt.x, pt.y) for pt in region.vertices]
                        draw.polygon(pts, fill=color)

            # Draw continuous traces and segments
            if geo and getattr(geo, "segments", None):
                for seg in geo.segments:
                    p1 = to_canvas(seg.start.x, seg.start.y)
                    p2 = to_canvas(seg.end.x, seg.end.y)
                    w_px = max(1, int(seg.width_mm * scale))
                    draw.line([p1, p2], fill=color, width=w_px)

            # Draw pad flashes
            if geo and getattr(geo, "flashes", None):
                for flash in geo.flashes:
                    cx, cy = to_canvas(flash.position.x, flash.position.y)
                    r_px = max(2, int((flash.size_x_mm / 2.0) * scale))
                    draw.ellipse([cx - r_px, cy - r_px, cx + r_px, cy + r_px], fill=color)

            # Draw drill holes
            if layer.drill_holes:
                for hole in layer.drill_holes:
                    cx, cy = to_canvas(hole.x_mm, hole.y_mm)
                    r_px = max(2, int((hole.diameter_mm / 2.0) * scale))
                    # Punch holes inside the copper canvas stack
                    draw.ellipse([cx - r_px, cy - r_px, cx + r_px, cy + r_px], fill=color)

    # 3. Graphical DFM Compliance Overlay Interface Layer
    for vio in audit.violations:
        if not vio.violation_points:
            continue
            
        # Select diagnostic indicator color based on incident classification
        v_col = (239, 68, 68, 220) if vio.severity == "FAILURE" else (245, 158, 11, 180)
        
        for vx, vy in vio.violation_points:
            cx, cy = to_canvas(vx, vy)
            r_px = 16  # Dynamic highlighting crosshair radius
            
            # Draw targeting halo
            draw.ellipse(
                [cx - r_px, cy - r_px, cx + r_px, cy + r_px],
                outline=v_col,
                width=2
            )
            # Center target locator pinpoint
            draw.ellipse(
                [cx - 3, cy - 3, cx + 3, cy + 3],
                fill=v_col
            )

    return img


def render_category_chart(audit: AuditResult) -> Optional[Image.Image]:
    """Generates structural statistical overview summaries for metrics panel reporting."""
    cat_counts: dict[str, dict[str, int]] = {}
    for v in audit.violations:
        if v.severity == "INFO":
            continue
        cat = v.category
        if cat not in cat_counts:
            cat_counts[cat] = {"FAILURE": 0, "WARNING": 0, "PASSED": 0}
        cat_counts[cat][v.severity] = cat_counts[cat].get(v.severity, 0) + 1

    if not cat_counts:
        return None

    categories = list(cat_counts.keys())
    row_h = 36
    width = 700
    height = 60 + len(categories) * row_h + 40
    img = Image.new("RGB", (width, height), (17, 19, 23))
    draw = ImageDraw.Draw(img)
    font = _load_font(13)
    title_font = _load_font(16)

    draw.text((20, 16), "DFM Incident Aggregation Metrics", fill=(232, 238, 255), font=title_font)

    max_total = max(sum(v for v in cat_counts[c].values()) for c in categories) or 1
    bar_x = 180
    bar_max_w = width - bar_x - 60

    for i, cat in enumerate(categories):
        y = 52 + i * row_h
        counts = cat_counts[cat]
        draw.text((10, y + 8), cat, fill=(160, 175, 200), font=font)

        x = bar_x
        for sev, col in [("FAILURE", (239, 68, 68)), ("WARNING", (245, 158, 11))]:
            cnt = counts.get(sev, 0)
            if cnt > 0:
                w = int((cnt / max_total) * bar_max_w)
                draw.rectangle([x, y + 6, x + w, y + 22], fill=col)
                x += w
                
        total = sum(counts.values())
        draw.text((x + 10, y + 8), f"({total})", fill=(100, 120, 140), font=font)

    return img






render_composite_board = render_board_composite
render_stats_chart = render_category_chart
