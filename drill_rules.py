"""Drill file DFM rules: hole sizes, aspect ratio, annular ring."""
from __future__ import annotations

from core.models import LayerData, Violation
from presets.manufacturers import ManufacturerSpec
from .base import Rule


class MinDrillSizeRule(Rule):
    rule_id = "DRL-001"
    rule_name = "Minimum Drill Diameter"
    category = "Drill"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        violations: list[Violation] = []
        drill_layers = [l for l in layers if l.is_drill]

        for layer in drill_layers:
            if not layer.drill_holes:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="WARNING",
                    message=f"Drill file {layer.filename} contains no parseable holes.",
                    layer=layer.layer_type.value,
                    fix_suggestion="Check that the drill file is in Excellon format with tool definitions.",
                ))
                continue

            min_drill = layer.min_drill_mm
            if min_drill < spec.min_drill_diameter_mm:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="FAILURE",
                    message=f"Smallest drill {min_drill:.3f}mm is below {spec.name} minimum of {spec.min_drill_diameter_mm}mm.",
                    layer=layer.layer_type.value,
                    measured=f"{min_drill:.3f} mm",
                    required=f"≥ {spec.min_drill_diameter_mm:.3f} mm",
                    fix_suggestion=f"Enlarge the smallest holes to {spec.min_drill_diameter_mm:.3f}mm or use a manufacturer with smaller drill capability.",
                ))
            else:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="PASSED",
                    message=f"All {layer.hole_count} drilled holes meet minimum diameter.",
                    layer=layer.layer_type.value,
                    measured=f"{min_drill:.3f} mm (smallest)",
                    required=f"≥ {spec.min_drill_diameter_mm:.3f} mm",
                ))
        return violations


class DrillAspectRatioRule(Rule):
    rule_id = "DRL-002"
    rule_name = "Drill Aspect Ratio"
    category = "Drill"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        violations: list[Violation] = []
        thickness = spec.typical_board_thickness_mm

        for layer in [l for l in layers if l.is_drill]:
            if not layer.drill_holes:
                continue
            min_drill = layer.min_drill_mm
            if min_drill <= 0:
                continue
            ratio = thickness / min_drill
            if ratio > spec.max_aspect_ratio:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="FAILURE",
                    message=f"Drill aspect ratio {ratio:.1f}:1 exceeds {spec.name} maximum of {spec.max_aspect_ratio}:1.",
                    layer=layer.layer_type.value,
                    measured=f"{ratio:.1f}:1 (board {thickness}mm / drill {min_drill:.3f}mm)",
                    required=f"≤ {spec.max_aspect_ratio}:1",
                    fix_suggestion="Increase smallest drill diameter or specify a thinner board stack-up.",
                ))
            else:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="PASSED",
                    message=f"Drill aspect ratio {ratio:.1f}:1 is plateable.",
                    layer=layer.layer_type.value,
                    measured=f"{ratio:.1f}:1",
                    required=f"≤ {spec.max_aspect_ratio}:1",
                ))
        return violations


class HoleCountRule(Rule):
    rule_id = "DRL-003"
    rule_name = "Drill Hole Inventory"
    category = "Drill"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        violations: list[Violation] = []
        for layer in [l for l in layers if l.is_drill]:
            count = layer.hole_count
            if count == 0:
                continue
            tools = sorted({round(h.diameter_mm, 3) for h in layer.drill_holes})
            tools_str = ", ".join(f"{t}mm" for t in tools)
            violations.append(Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="INFO",
                message=f"{count} holes using {len(tools)} unique tool size(s): {tools_str}.",
                layer=layer.layer_type.value,
                measured=f"{count} holes",
            ))
        return violations


class AnnularRingRule(Rule):
    """
    Estimate annular ring by checking that the smallest pad in copper is large
    enough relative to the smallest drill.
    """
    rule_id = "DRL-004"
    rule_name = "Annular Ring (Estimated)"
    category = "Drill"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        copper_layers = [l for l in layers if l.is_copper]
        drill_layers = [l for l in layers if l.is_drill]
        if not copper_layers or not drill_layers:
            return []

        # Use the smallest drill as the reference
        min_drill = min(
            (l.min_drill_mm for l in drill_layers if l.min_drill_mm > 0),
            default=0.0,
        )
        if min_drill <= 0:
            return []

        # Smallest circular pad on a copper layer (minus traces).
        # We approximate by looking for circular apertures larger than
        # 3× min trace width — those are likely pads, not traces.
        candidate_pads: list[float] = []
        trace_threshold = spec.min_trace_width_mm * 3
        for layer in copper_layers:
            for ap in layer.apertures:
                if ap.shape == "C" and ap.size_mm >= trace_threshold:
                    candidate_pads.append(ap.size_mm)

        if not candidate_pads:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="INFO",
                message="No clear pad apertures found for annular ring estimation.",
                fix_suggestion="Annular ring will be verified by your manufacturer's CAM department.",
            )]

        smallest_pad = min(candidate_pads)
        annular = (smallest_pad - min_drill) / 2.0

        if annular < 0:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="FAILURE",
                message=f"Smallest pad ({smallest_pad:.3f}mm) is smaller than smallest drill ({min_drill:.3f}mm). Drill will breakout.",
                measured=f"Pad {smallest_pad:.3f}mm vs Drill {min_drill:.3f}mm",
                required=f"Pad ≥ Drill + {spec.min_annular_ring_mm * 2:.3f}mm",
                fix_suggestion="Increase pad sizes in your CAD library or reduce drill sizes.",
            )]

        if annular < spec.min_annular_ring_mm:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="WARNING",
                message=f"Estimated annular ring {annular:.3f}mm is below {spec.name} minimum of {spec.min_annular_ring_mm}mm.",
                measured=f"≈ {annular:.3f} mm",
                required=f"≥ {spec.min_annular_ring_mm:.3f} mm",
                fix_suggestion=f"Increase pad diameters by at least {(spec.min_annular_ring_mm - annular) * 2:.3f}mm.",
            )]

        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="PASSED",
            message=f"Estimated annular ring {annular:.3f}mm meets the manufacturer minimum.",
            measured=f"≈ {annular:.3f} mm",
            required=f"≥ {spec.min_annular_ring_mm:.3f} mm",
        )]









