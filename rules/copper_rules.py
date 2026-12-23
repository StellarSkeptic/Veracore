"""Copper layer DFM rules: trace width, aperture sizes."""
from __future__ import annotations

from core.models import LayerData, Violation
from presets.manufacturers import ManufacturerSpec
from .base import Rule


class MinTraceWidthRule(Rule):
    rule_id = "CU-001"
    rule_name = "Minimum Trace Width"
    category = "Copper"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        violations: list[Violation] = []
        copper_layers = [l for l in layers if l.is_copper]
        if not copper_layers:
            return []

        for layer in copper_layers:
            min_aperture = layer.min_aperture_mm
            if min_aperture <= 0:
                continue
            if min_aperture < spec.min_trace_width_mm:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="FAILURE",
                    message=f"Minimum aperture {min_aperture:.3f}mm is below {spec.name} trace minimum.",
                    layer=layer.layer_type.value,
                    measured=f"{min_aperture:.3f} mm",
                    required=f"≥ {spec.min_trace_width_mm:.3f} mm",
                    fix_suggestion=f"Increase all narrow traces to at least {spec.min_trace_width_mm:.3f}mm "
                                   f"({spec.min_trace_width_mm * 39.37:.1f} mil) in your CAD tool.",
                ))
            else:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="PASSED",
                    message=f"All apertures meet minimum trace width.",
                    layer=layer.layer_type.value,
                    measured=f"{min_aperture:.3f} mm",
                    required=f"≥ {spec.min_trace_width_mm:.3f} mm",
                ))
        return violations


class ApertureSummaryRule(Rule):
    rule_id = "CU-002"
    rule_name = "Aperture Inventory"
    category = "Copper"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        violations: list[Violation] = []
        for layer in [l for l in layers if l.is_copper]:
            aperture_count = len(layer.apertures)
            if aperture_count == 0:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="WARNING",
                    message=f"No aperture definitions found in {layer.filename}.",
                    layer=layer.layer_type.value,
                    fix_suggestion="Verify the file is a valid Gerber RS-274X export.",
                ))
            else:
                circles = sum(1 for a in layer.apertures if a.shape == "C")
                rects = sum(1 for a in layer.apertures if a.shape == "R")
                obrounds = sum(1 for a in layer.apertures if a.shape == "O")
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="INFO",
                    message=f"{aperture_count} apertures defined ({circles} circular, {rects} rect, {obrounds} obround).",
                    layer=layer.layer_type.value,
                    measured=f"{aperture_count} apertures",
                ))
        return violations


class CopperPairingRule(Rule):
    """Top copper without bottom copper (or vice versa) is unusual."""
    rule_id = "CU-003"
    rule_name = "Copper Layer Symmetry"
    category = "Copper"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        from core.models import LayerType
        types = {l.layer_type for l in layers}
        has_top = LayerType.TOP_COPPER in types
        has_bot = LayerType.BOTTOM_COPPER in types
        if has_top and not has_bot:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="WARNING",
                message="Top copper is present but bottom copper is missing.",
                fix_suggestion="Single-sided boards are valid but uncommon; confirm this is intentional.",
            )]
        if has_bot and not has_top:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="WARNING",
                message="Bottom copper is present but top copper is missing.",
                fix_suggestion="Verify top copper layer was exported.",
            )]
        if has_top and has_bot:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="PASSED",
                message="Top and bottom copper layers are paired correctly.",
            )]
        return []




