"""Board-level DFM rules: dimensions, layer count, completeness."""
from __future__ import annotations

from core.models import LayerData, LayerType, Violation
from presets.manufacturers import ManufacturerSpec
from .base import Rule


class BoardSizeRule(Rule):
    rule_id = "BRD-001"
    rule_name = "Board Maximum Size"
    category = "Board"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        if not layers:
            return []
        widths = [l.width_mm for l in layers if l.width_mm > 0]
        heights = [l.height_mm for l in layers if l.height_mm > 0]
        if not widths or not heights:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="WARNING",
                message="Could not determine board dimensions from any uploaded layer.",
                fix_suggestion="Ensure at least one Gerber file contains valid coordinates.",
            )]
        max_w = max(widths)
        max_h = max(heights)
        max_dim = max(max_w, max_h)

        if max_dim > spec.max_board_size_mm:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="FAILURE",
                message=f"Board dimension {max_dim:.2f}mm exceeds {spec.name} maximum of {spec.max_board_size_mm}mm.",
                measured=f"{max_w:.2f} × {max_h:.2f} mm",
                required=f"≤ {spec.max_board_size_mm} mm",
                fix_suggestion=f"Reduce board to fit within {spec.max_board_size_mm}mm or split into multiple boards.",
            )]
        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="PASSED",
            message=f"Board size {max_w:.2f} × {max_h:.2f}mm is within manufacturer limits.",
            measured=f"{max_w:.2f} × {max_h:.2f} mm",
            required=f"≤ {spec.max_board_size_mm} mm",
        )]


class BoardMinimumSizeRule(Rule):
    rule_id = "BRD-002"
    rule_name = "Board Minimum Size"
    category = "Board"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        if not layers:
            return []
        widths = [l.width_mm for l in layers if l.width_mm > 0]
        heights = [l.height_mm for l in layers if l.height_mm > 0]
        if not widths or not heights:
            return []
        min_dim = min(min(widths), min(heights))
        if min_dim < spec.min_board_size_mm:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="FAILURE",
                message=f"Board dimension {min_dim:.2f}mm is below {spec.name} minimum of {spec.min_board_size_mm}mm.",
                measured=f"{min_dim:.2f} mm",
                required=f"≥ {spec.min_board_size_mm} mm",
                fix_suggestion="Add a panelization border or increase board outline size.",
            )]
        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="PASSED",
            message="Board size meets minimum manufacturable dimensions.",
            measured=f"{min_dim:.2f} mm",
            required=f"≥ {spec.min_board_size_mm} mm",
        )]


class FileCompletenessRule(Rule):
    rule_id = "BRD-003"
    rule_name = "File Set Completeness"
    category = "Completeness"

    REQUIRED_LAYERS = {
        LayerType.TOP_COPPER: "Top Copper layer",
        LayerType.BOTTOM_COPPER: "Bottom Copper layer",
        LayerType.DRILL: "Drill file (.drl)",
        LayerType.BOARD_OUTLINE: "Board Outline / Edge Cuts",
    }

    RECOMMENDED_LAYERS = {
        LayerType.TOP_SOLDERMASK: "Top Soldermask",
        LayerType.BOTTOM_SOLDERMASK: "Bottom Soldermask",
        LayerType.TOP_SILKSCREEN: "Top Silkscreen",
    }

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        present = {l.layer_type for l in layers}
        violations: list[Violation] = []

        missing_required = [
            label for ltype, label in self.REQUIRED_LAYERS.items()
            if ltype not in present
        ]
        if missing_required:
            violations.append(Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="FAILURE",
                message=f"Missing required layer(s): {', '.join(missing_required)}.",
                required="Top Cu, Bottom Cu, Drill, Outline",
                measured=f"{len(present)} layer(s) detected",
                fix_suggestion="Re-export the full Gerber file set from your CAD tool with all required layers selected.",
            ))
        else:
            violations.append(Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="PASSED",
                message="All required manufacturing layers are present.",
                measured=f"{len(present)} layer(s) detected",
            ))

        missing_recommended = [
            label for ltype, label in self.RECOMMENDED_LAYERS.items()
            if ltype not in present
        ]
        if missing_recommended:
            violations.append(Violation(
                rule_id="BRD-004",
                rule_name="Recommended Layers",
                category=self.category,
                severity="WARNING",
                message=f"Missing recommended layer(s): {', '.join(missing_recommended)}.",
                fix_suggestion="Add these layers for a production-ready file set; most factories charge extra without them.",
            ))

        return violations


class LayerCountRule(Rule):
    rule_id = "BRD-005"
    rule_name = "Layer Count Support"
    category = "Board"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        copper_layers = [l for l in layers if l.is_copper]
        count = len(copper_layers)
        if count == 0:
            return []
        if count not in spec.layer_count_supported:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="WARNING",
                message=f"{count}-layer board may not be a standard offering for {spec.name}.",
                measured=f"{count} copper layer(s)",
                required=f"Standard: {', '.join(str(c) for c in spec.layer_count_supported)}",
                fix_suggestion="Confirm with manufacturer; non-standard layer counts may have minimum order quantities.",
            )]
        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="PASSED",
            message=f"{count}-layer board is a standard offering.",
            measured=f"{count} copper layer(s)",
        )]


class AspectRatioRule(Rule):
    rule_id = "BRD-006"
    rule_name = "Board Aspect Ratio"
    category = "Board"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        widths = [l.width_mm for l in layers if l.width_mm > 0]
        heights = [l.height_mm for l in layers if l.height_mm > 0]
        if not widths or not heights:
            return []
        w = max(widths)
        h = max(heights)
        if w == 0 or h == 0:
            return []
        ratio = max(w, h) / min(w, h)
        if ratio > 5.0:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="WARNING",
                message=f"Extreme aspect ratio of {ratio:.2f}:1 may cause warping during reflow.",
                measured=f"{ratio:.2f}:1",
                required="≤ 5:1 recommended",
                fix_suggestion="Add panelization with break-off tabs or increase the narrow dimension.",
            )]
        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="PASSED",
            message=f"Aspect ratio of {ratio:.2f}:1 is within healthy limits.",
            measured=f"{ratio:.2f}:1",
        )]

# --- RUNTIME COMPATIBILITY ALIAS ---
CompletenessRule = FileCompletenessRule






