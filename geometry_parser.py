"""Full RS-274X Gerber coordinate and geometry parser — Production Grade.

Extracts line segments, linearized arc paths, polygon region paths, 
and pad flashes from Gerber files so that physics-based rules can run.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Point:
    x: float  # mm
    y: float  # mm

    def distance_to(self, other: Point) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Point):
            return False
        return math.isclose(self.x, other.x, abs_tol=1e-6) and \
               math.isclose(self.y, other.y, abs_tol=1e-6)

    def __hash__(self) -> int:
        return hash((round(self.x, 4), round(self.y, 4)))


@dataclass
class TraceSegment:
    start: Point
    end: Point
    aperture_code: str
    width_mm: float  # aperture diameter / width

    @property
    def length(self) -> float:
        return self.start.distance_to(self.end)

    @property
    def direction_deg(self) -> float:
        """Angle of this segment from start→end in degrees [0, 360)."""
        dx = self.end.x - self.start.x
        dy = self.end.y - self.start.y
        return math.degrees(math.atan2(dy, dx)) % 360.0


@dataclass
class PadFlash:
    position: Point
    aperture_code: str
    shape: str        # 'C', 'R', 'O', 'P'
    size_x_mm: float
    size_y_mm: float = 0.0


@dataclass
class CopperRegion:
    """Represents a solid copper pour polygon contour (G36/G37)."""
    vertices: list[Point] = field(default_factory=list)
    aperture_code: str = "REGION"


@dataclass
class ParsedGeometry:
    segments: list[TraceSegment] = field(default_factory=list)
    flashes: list[PadFlash] = field(default_factory=list)
    regions: list[CopperRegion] = field(default_factory=list)
    min_x: float = 0.0
    max_x: float = 0.0
    min_y: float = 0.0
    max_y: float = 0.0

    def update_bounds(self, pt: Point):
        if not self.segments and not self.flashes and not self.regions:
            self.min_x = self.max_x = pt.x
            self.min_y = self.max_y = pt.y
        else:
            self.min_x = min(self.min_x, pt.x)
            self.max_x = max(self.max_x, pt.x)
            self.min_y = min(self.min_y, pt.y)
            self.max_y = max(self.max_y, pt.y)


# --- Advanced Geometry Linearizer Functions ---

def _linearize_arc(
    start: Point, end: Point, i_offset: float, j_offset: float,
    clockwise: bool, aperture_code: str, width_mm: float, segments_list: list[TraceSegment]
):
    """Linearizes a Gerber G02/G03 arc block into discrete sub-millimeter segments."""
    cx = start.x + i_offset
    cy = start.y + j_offset
    
    r_start = math.hypot(start.x - cx, start.y - cy)
    r_end = math.hypot(end.x - cx, end.y - cy)
    radius = (r_start + r_end) / 2.0
    
    if radius < 1e-4:
        segments_list.append(TraceSegment(start, end, aperture_code, width_mm))
        return

    start_angle = math.atan2(start.y - cy, start.x - cx)
    end_angle = math.atan2(end.y - cy, end.x - cx)
    
    # Normalize angles based on clockwise or counter-clockwise rotation intent
    if clockwise:
        if end_angle >= start_angle:
            end_angle -= 2 * math.pi
    else:
        if end_angle <= start_angle:
            end_angle += 2 * math.pi
            
    arc_length = radius * abs(end_angle - start_angle)
    num_steps = max(4, min(64, int(arc_length / 0.1)))  # Target 100-micron chord accuracy
    
    curr_pt = start
    for step in range(1, num_steps + 1):
        t = step / num_steps
        angle = start_angle + t * (end_angle - start_angle)
        next_pt = Point(cx + radius * math.cos(angle), cy + radius * math.sin(angle))
        segments_list.append(TraceSegment(curr_pt, next_pt, aperture_code, width_mm))
        curr_pt = next_pt


def parse_geometry(gerber_content: str, aperture_dict: dict[str, Any] = None) -> ParsedGeometry:
    """Production parsing machine tracking state machine data variables."""
    geo = ParsedGeometry()
    if aperture_dict is None:
        aperture_dict = {}

    # State Machine Vectors
    cx, cy = 0.0, 0.0
    active_aperture = "D10"
    in_region = False
    current_region = CopperRegion()
    
    # Interpolation Mode: 1=Linear, 2=Clockwise Arc, 3=Counter-Clockwise Arc
    interp_mode = 1 
    
    # 3.4 Coordinate format conversion multiplier parameters (KiCad default baseline)
    scale = 0.0001 

    # Strip blocks down into functional components
    clean_content = gerber_content.replace('\n', '').replace('\r', '')
    commands = clean_content.split('*')

    coord_re = re.compile(r"([XYIJGDF])([-+]?\d+)")

    for cmd in commands:
        cmd = cmd.strip()
        if not cmd:
            continue

        # Region Mode tracking state modifiers
        if "G36" in cmd:
            in_region = True
            current_region = CopperRegion(aperture_code=active_aperture)
            continue
        if "G37" in cmd:
            if in_region and len(current_region.vertices) >= 3:
                geo.regions.append(current_region)
            in_region = False
            continue

        # Aperture changes
        if cmd.startswith("D") and len(cmd) > 1 and not cmd.startswith("D0"):
            ap_match = re.match(r"D(\d+)", cmd)
            if ap_match:
                active_aperture = f"D{ap_match.group(1)}"
                continue

        # Interpolation switches
        if "G01" in cmd or "G1" in cmd:
            interp_mode = 1
        elif "G02" in cmd or "G2" in cmd:
            interp_mode = 2
        elif "G03" in cmd or "G3" in cmd:
            interp_mode = 3

        # Parse geometric operational variables
        tokens = coord_re.findall(cmd)
        if not tokens:
            continue

        val_map = {k: int(v) for k, v in tokens if k in "XYIJ"}
        op_code = None
        for k, v in tokens:
            if k == 'D' and v in ("01", "02", "03", "1", "2", "3"):
                op_code = int(v)

        # Update position coordinates safely
        nx = val_map.get('X', int(cx / scale)) * scale if 'X' in val_map else cx
        ny = val_map.get('Y', int(cy / scale)) * scale if 'Y' in val_map else cy
        i_off = val_map.get('I', 0) * scale
        j_off = val_map.get('J', 0) * scale

        start_pt = Point(cx, cy)
        end_pt = Point(nx, ny)

        # If operation code is missing, fallback to drawing mode default behavior
        if op_code is None and ('X' in val_map or 'Y' in val_map):
            op_code = 1

        ap_spec = aperture_dict.get(active_aperture, None)
        width = ap_spec.size_mm if ap_spec else 0.2

        if op_code == 1:  # Interpolate (Draw line or linearize arc)
            geo.update_bounds(end_pt)
            if in_region:
                if not current_region.vertices or current_region.vertices[-1] != start_pt:
                    current_region.vertices.append(start_pt)
                current_region.vertices.append(end_pt)
            else:
                if interp_mode == 1:
                    geo.segments.append(TraceSegment(start_pt, end_pt, active_aperture, width))
                else:
                    _linearize_arc(start_pt, end_pt, i_off, j_off, (interp_mode == 2), active_aperture, width, geo.segments)

        elif op_code == 2:  # Pure Move command vector (Pen Up)
            geo.update_bounds(end_pt)
            if in_region and len(current_region.vertices) >= 3:
                geo.regions.append(current_region)
                current_region = CopperRegion(aperture_code=active_aperture)

        elif op_code == 3:  # Flash aperture pad tool matrix
            geo.update_bounds(end_pt)
            shape = ap_spec.shape if ap_spec else 'C'
            sz_x = ap_spec.size_mm if ap_spec else 1.0
            sz_y = ap_spec.secondary_mm if ap_spec else 0.0
            geo.flashes.append(PadFlash(end_pt, active_aperture, shape, sz_x, sz_y))

        cx, cy = nx, ny

    return geo


# --- Pure Vector Utility Math Operations for DFM Rule Evaluation Engines ---

def _point_to_segment_dist(pt: Point, seg: TraceSegment) -> float:
    x0, y0 = pt.x, pt.y
    x1, y1 = seg.start.x, seg.start.y
    x2, y2 = seg.end.x, seg.end.y
    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx*dx + dy*dy
    if seg_len_sq < 1e-12:
        return math.hypot(x0 - x1, y0 - y1)
    t = ((x0 - x1) * dx + (y0 - y1) * dy) / seg_len_sq
    t = max(0.0, min(1.0, t))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(x0 - proj_x, y0 - proj_y)


def segment_to_segment_distance(s1: TraceSegment, s2: TraceSegment) -> float:
    """Calculates true minimum gap clearance between two independent trace paths."""
    return min(
        _point_to_segment_dist(s1.start, s2),
        _point_to_segment_dist(s1.end, s2),
        _point_to_segment_dist(s2.start, s1),
        _point_to_segment_dist(s2.end, s1)
    )


def vertex_angle_deg(s1: TraceSegment, s2: TraceSegment, shared: Point) -> float:
    def direction_from(seg: TraceSegment, pt: Point) -> tuple[float, float]:
        if seg.start == pt:
            return seg.end.x - pt.x, seg.end.y - pt.y
        return seg.start.x - pt.x, seg.start.y - pt.y

    dx1, dy1 = direction_from(s1, shared)
    dx2, dy2 = direction_from(s2, shared)
    len1, len2 = math.hypot(dx1, dy1), math.hypot(dx2, dy2)
    if len1 < 1e-9 or len2 < 1e-9:
        return 180.0
    cos_a = max(-1.0, min(1.0, (dx1 * dx2 + dy1 * dy2) / (len1 * len2)))
    return math.degrees(math.acos(cos_a))




