"""Core data models for VeraCore AI — Production Grade."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal, Optional


Severity = Literal["PASSED", "WARNING", "FAILURE", "INFO"]


class LayerType(str, Enum):
    """PCB layer classification."""
    TOP_COPPER = "Top Copper"
    BOTTOM_COPPER = "Bottom Copper"
    INNER_COPPER = "Inner Copper"
    TOP_SOLDERMASK = "Top Soldermask"
    BOTTOM_SOLDERMASK = "Bottom Soldermask"
    TOP_SILKSCREEN = "Top Silkscreen"
    BOTTOM_SILKSCREEN = "Bottom Silkscreen"
    TOP_PASTE = "Top Paste"
    BOTTOM_PASTE = "Bottom Paste"
    BOARD_OUTLINE = "Board Outline"
    DRILL = "Drill"
    UNKNOWN = "Unknown"


@dataclass
class Aperture:
    """Represents an aperture definition tool extracted from an RS-274X Gerber file."""
    code: str            # e.g. "D10"
    shape: str           # "C" (circle), "R" (rect), "O" (obround), "P" (polygon), "M" (macro)
    size_mm: float       # primary dimension (diameter for C, width for R)
    secondary_mm: float = 0.0  # secondary dimension for R/O
    raw: str = ""        # original definition string


@dataclass
class DrillHole:
    """A single drilled mechanical hole coordinate entry."""
    diameter_mm: float
    x_mm: float
    y_mm: float
    plated: bool = True


@dataclass
class LayerBounds:
    """True spatial boundaries for geometric path normalization mapping."""
    min_x: float = 0.0
    max_x: float = 0.0
    min_y: float = 0.0
    max_y: float = 0.0

    @property
    def width(self) -> float:
        return max(0.0, self.max_x - self.min_x)

    @property
    def height(self) -> float:
        return max(0.0, self.max_y - self.min_y)


@dataclass
class LayerData:
    """Parsed telemetry data container from an ingested hardware layer."""
    filename: str
    layer_type: LayerType
    file_path: str
    file_size_kb: float
    width_mm: float = 0.0
    height_mm: float = 0.0
    token_count: int = 0
    apertures: list[Aperture] = field(default_factory=list)
    drill_holes: list[DrillHole] = field(default_factory=list)
    bounds: LayerBounds = field(default_factory=LayerBounds)
    render_path: Optional[str] = None
    parse_error: Optional[str] = None
    geometry: Optional[Any] = None   # Extended geometry vectors

    @property
    def is_copper(self) -> bool:
        return self.layer_type in (
            LayerType.TOP_COPPER,
            LayerType.BOTTOM_COPPER,
            LayerType.INNER_COPPER,
        )

    @property
    def is_drill(self) -> bool:
        return self.layer_type == LayerType.DRILL

    @property
    def min_aperture_mm(self) -> float:
        circulars = [a.size_mm for a in self.apertures if a.shape == "C" and a.size_mm > 0]
        return min(circulars) if circulars else 0.0

    @property
    def min_drill_mm(self) -> float:
        if not self.drill_holes:
            return 0.0
        return min(h.diameter_mm for h in self.drill_holes if h.diameter_mm > 0)

    @property
    def hole_count(self) -> int:
        return len(self.drill_holes)


@dataclass
class Violation:
    """A single DFM rule compliance violation finding."""
    rule_id: str
    rule_name: str
    category: str            # e.g. "Copper", "Drill", "Board"
    severity: Severity
    message: str
    layer: Optional[str] = None
    measured: Optional[str] = None
    required: Optional[str] = None
    fix_suggestion: Optional[str] = None
    violation_points: list[tuple[float, float]] = field(default_factory=list)  # (x_mm, y_mm)


@dataclass
class AuditResult:
    """Production final validation ledger aggregation."""
    project_name: str
    manufacturer: str
    layers: list[LayerData]
    violations: list[Violation]
    metrics: dict[str, Any] = field(default_factory=dict)
    overall_status: Severity = "PASSED"

    @property
    def failures(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "FAILURE"]

    @property
    def warnings(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "WARNING"]

    @property
    def passes(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "PASSED"]

    @property
    def score(self) -> int:
        """Asymptotically stabilized 0-100 hardware manufacturability score."""
        total_checks = len([v for v in self.violations if v.severity != "INFO"])
        if total_checks == 0:
            return 100
        
        # Base penalties
        f_penalty = len(self.failures) * 12
        w_penalty = len(self.warnings) * 4
        
        # Soften penalty curve for ultra-dense failure matrices to keep score expressive
        total_penalty = f_penalty + w_penalty
        if total_penalty > 60:
            # Shift into a non-linear decay scale once score drops below 40%
            excess = total_penalty - 60
            total_penalty = 60 + (excess ** 0.6)

        score = 100 - total_penalty
        return max(0, min(100, int(score)))






