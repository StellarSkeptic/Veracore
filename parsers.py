"""Parsers for Gerber RS-274X and Excellon drill files — Production Grade.

Bridges raw coordinate ingestion with the central LayerBounds structural framework.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from .models import Aperture, DrillHole, LayerData, LayerType, LayerBounds
from .layer_detector import detect_layer_type
from .geometry_parser import parse_geometry

try:
    from pygerber.gerberx3.api.v2 import GerberFile
    PYGERBER_AVAILABLE = True
except ImportError:
    PYGERBER_AVAILABLE = False


# --- Bulletproof Aperture Definition Regular Expression Matcher Matrix ---
_AD_PATTERN = re.compile(
    r"%ADD(\d+)([CROPM])(?:,([\d.X]+))?\*?%?\*?",
    re.IGNORECASE,
)


def _parse_apertures(content: str) -> list[Aperture]:
    """Extract aperture configurations from raw Gerber header definitions."""
    apertures: list[Aperture] = []
    for match in _AD_PATTERN.finditer(content):
        code = f"D{match.group(1)}"
        shape = match.group(2).upper()
        params = match.group(3) or ""
        
        size_x = 0.0
        size_y = 0.0
        if params:
            if "X" in params.upper():
                parts = params.upper().split("X")
                try:
                    size_x = float(parts[0])
                    size_y = float(parts[1])
                except ValueError:
                    pass
            else:
                try:
                    size_x = float(params)
                except ValueError:
                    pass
                    
        apertures.append(Aperture(
            code=code,
            shape=shape,
            size_mm=size_x,
            secondary_mm=size_y,
            raw=match.group(0)
        ))
    return apertures


def _parse_gerber_custom(content: str, layer: LayerData) -> LayerData:
    """Ingests raw coordinate sequences and maps geometric bounding limits directly."""
    apertures = _parse_apertures(content)
    layer.apertures = apertures
    
    # Create an active map for tracking custom aperture dimensions
    ap_dict = {ap.code: ap for ap in apertures}
    
    # Fire up our new high-precision coordinate math layout model
    geo = parse_geometry(content, ap_dict)
    layer.geometry = geo
    
    # Sync structural spatial limits directly into the parent layer bounds object
    layer.bounds = LayerBounds(
        min_x=geo.min_x,
        max_x=geo.max_x,
        min_y=geo.min_y,
        max_y=geo.max_y
    )
    
    # Populate fallback metrics if explicit dimension vectors aren't assigned yet
    layer.width_mm = geo.max_x - geo.min_x
    layer.height_mm = geo.max_y - geo.min_y
    
    # Count command sequences
    layer.token_count = len([ln for ln in content.split("*") if ln.strip()])
    return layer


def _parse_excellon_drill(content: str, layer: LayerData) -> LayerData:
    """Parses mechanical hole tracks, mapping tool diameters and trailing scaling parameters."""
    holes: list[DrillHole] = []
    tool_diameters: dict[str, float] = {}
    active_tool: str | None = None
    
    # Default metric configuration parameters (Standard fallback)
    coord_scale = 0.01 
    plated = True

    # Scrapers
    _TOOL_DEF = re.compile(r"^T(\d+)C([\d.]+)$")
    _COORD = re.compile(r"^X([-+]?\d+)Y([-+]?\d+)")

    if "INCH" in content.upper():
        coord_scale = 0.00254  # Convert mil/inch steps down to millimeter baselines
    elif "METRIC" in content.upper():
        coord_scale = 0.001

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(";") or line.startswith("%"):
            continue
            
        # Extract plated status flags
        if "NON_PLATED" in line.upper() or "NPTH" in line.upper():
            plated = False
            continue
        elif "PLATED" in line.upper() or "PTH" in line.upper():
            plated = True
            continue

        # Map drilling bit classifications
        tm_def = _TOOL_DEF.match(line)
        if tm_def:
            t_id = str(int(tm_def.group(1)))
            try:
                tool_diameters[t_id] = float(tm_def.group(2))
            except ValueError:
                pass
            continue

        # Handle simple tracking switches
        if line.startswith("T") and "C" not in line:
            t_match = re.match(r"^T(\d+)", line)
            if t_match:
                active_tool = str(int(t_match.group(1)))
            continue

        # Parse coordinate layout arrays
        cm = _COORD.match(line)
        if cm and active_tool and active_tool in tool_diameters:
            try:
                x = float(cm.group(1)) * coord_scale
                y = float(cm.group(2)) * coord_scale
                holes.append(DrillHole(
                    diameter_mm=tool_diameters[active_tool],
                    x_mm=x,
                    y_mm=y,
                    plated=plated,
                ))
            except ValueError:
                continue

    layer.drill_holes = holes
    layer.token_count = len([ln for ln in content.splitlines() if ln.strip()])

    if holes:
        xs = [h.x_mm for h in holes]
        ys = [h.y_mm for h in holes]
        layer.bounds = LayerBounds(
            min_x=min(xs),
            max_x=max(xs),
            min_y=min(ys),
            max_y=max(ys)
        )
        layer.width_mm = max(xs) - min(xs)
        layer.height_mm = max(ys) - min(ys)

    return layer


def parse_file(file_path: str, original_name: str | None = None) -> LayerData:
    """Auto-routes incoming stream data targets straight into specialized telemetry tools."""
    name = original_name or os.path.basename(file_path)
    ltype = detect_layer_type(name)
    
    layer = LayerData(
        filename=name,
        layer_type=ltype,
        file_path=file_path,
        file_size_kb=round(os.path.getsize(file_path) / 1024.0, 2) if os.path.exists(file_path) else 0.0,
    )

    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()

    if ltype == LayerType.DRILL:
        return _parse_excellon_drill(content, layer)
    else:
        # Pass data blocks through custom geometry tracking framework
        return _parse_gerber_custom(content, layer)





