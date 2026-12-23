"""Project-level audit orchestrator — Production Grade with Integrated Clearance Engine."""
from __future__ import annotations

import os
from typing import Any

from .models import AuditResult, LayerData, Violation, LayerBounds
from .parsers import parse_file
from presets.manufacturers import ManufacturerSpec, get_preset
from rules import ALL_RULES
from rules.clearance import check_polygon_clearance


def analyze_project(
    file_paths: list[tuple[str, str]],
    manufacturer_code: str = "ipc2",
    project_name: str = "Untitled Project",
) -> AuditResult:
    """
    Run a production-grade DFM audit with composite spatial bounding analysis.
    """
    spec = get_preset(manufacturer_code)
    layers: list[LayerData] = []
    
    # 1. Parse all incoming Gerber files into structural layers
    for disk_path, original_name in file_paths:
        if not os.path.exists(disk_path):
            continue
        try:
            layer = parse_file(disk_path, original_name)
            layers.append(layer)
        except Exception as exc:
            from .models import LayerType
            layers.append(LayerData(
                filename=original_name,
                layer_type=LayerType.UNKNOWN,
                file_path=disk_path,
                file_size_kb=round(os.path.getsize(disk_path) / 1024.0, 2) if os.path.exists(disk_path) else 0.0,
                parse_error=str(exc),
            ))

    # 2. Run our adaptive rule runner
    violations: list[Violation] = []
    for rule_cls in ALL_RULES:
        try:
            rule = rule_cls()
            results = rule.check(layers, spec)
            violations.extend(results)
        except Exception as exc:
            violations.append(Violation(
                rule_id=getattr(rule_cls, "rule_id", "ERR-001"),
                rule_name=getattr(rule_cls, "rule_name", "Execution Fault"),
                category=getattr(rule_cls, "category", "System"),
                severity="WARNING",
                message=f"Rule check failed gracefully during execution trace: {exc}",
            ))

    # ---- STEP 2 CLEARANCE INTEGRATION SWEEP ----
    # Evaluates clearances between solid copper plane regions and nearby routing elements
    min_clearance_target = getattr(spec, "min_clearance_mm", 0.20)
    for layer in layers:
        if hasattr(layer, 'is_copper') and layer.is_copper:
            try:
                clearance_violations = check_polygon_clearance(layer, min_clearance_mm=min_clearance_target)
                violations.extend(clearance_violations)
            except Exception as exc:
                violations.append(Violation(
                    rule_id="ERR-CLR",
                    rule_name="Clearance Scan Fault",
                    category="Clearance",
                    severity="WARNING",
                    message=f"Geometric spatial clearance check failed gracefully on {layer.filename}: {exc}",
                ))

    # 3. Calculate Global Spatial Layout Bounds (Handles off-center designs flawlessly)
    valid_bounds = [l.bounds for l in layers if (l.bounds.max_x > l.bounds.min_x and l.bounds.max_y > l.bounds.min_y)]
    
    if valid_bounds:
        composite_min_x = min(b.min_x for b in valid_bounds)
        composite_max_x = max(b.max_x for b in valid_bounds)
        composite_min_y = min(b.min_y for b in valid_bounds)
        composite_max_y = max(b.max_y for b in valid_bounds)
        board_w = composite_max_x - composite_min_x
        board_h = composite_max_y - composite_min_y
    else:
        widths = [l.width_mm for l in layers if l.width_mm > 0]
        heights = [l.height_mm for l in layers if l.height_mm > 0]
        board_w = max(widths) if widths else 0.0
        board_h = max(heights) if heights else 0.0

    # Ensure layer properties reflect the absolute calculated values
    for l in layers:
        if l.width_mm == 0.0 and board_w > 0.0:
            l.width_mm = board_w
            l.height_mm = board_h

    board_area_cm2 = (board_w * board_h) / 100.0

    # 4. Gather high-fidelity data metrics
    total_apertures = sum(len(l.apertures) for l in layers)
    total_holes = sum(l.hole_count for l in layers)
    total_tokens = sum(l.token_count for l in layers)

    # Industry baseline evaluation formula
    base_cost = board_area_cm2 * spec.cost_per_cm2_usd * 5
    estimated_cost = max(5.00, base_cost) if board_area_cm2 > 0 else 0.00

    metrics: dict[str, Any] = {
        "board_width_mm": round(board_w, 2),
        "board_height_mm": round(board_h, 2),
        "board_area_cm2": round(board_area_cm2, 2),
        "layer_count": len([l for l in layers if l.is_copper]),
        "total_layers": len(layers),
        "total_apertures": total_apertures,
        "total_holes": total_holes,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(estimated_cost, 2),
        "manufacturer": spec.name,
    }

    # 5. Roll up strict execution statuses
    severities = {v.severity for v in violations if v.severity != "INFO"}
    if "FAILURE" in severities:
        overall = "FAILURE"
    elif "WARNING" in severities:
        overall = "WARNING"
    else:
        overall = "PASSED"

    return AuditResult(
        project_name=project_name,
        manufacturer=spec.name,
        layers=layers,
        violations=violations,
        metrics=metrics,
        overall_status=overall,
    )




