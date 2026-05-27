"""Physics-based geometry rules: acid traps, clearance, copper sliver, edge clearance."""
from __future__ import annotations

import math
from collections import defaultdict
from typing import TYPE_CHECKING

from core.models import LayerData, LayerType, Violation
from core.geometry_parser import (
    GeometryData, Point, TraceSegment,
    angle_between_segments, segment_to_segment_distance,
)
from presets.manufacturers import ManufacturerSpec
from .base import Rule


# ── Acid Trap Rule ────────────────────────────────────────────────────────────

class AcidTrapRule(Rule):
    """
    Detect trace junctions where two traces meet at an acute angle (< 60°).
    During PCB etching, etchant pools at acute corners and causes over-etching,
    creating reliability failures invisible to visual inspection.
    """
    rule_id = "GEO-001"
    rule_name = "Acid Trap Detection"
    category = "Geometry"
    THRESHOLD_DEG = 60.0   # angles below this are acid traps
    ENDPOINT_TOLERANCE = 0.05  # mm — two points considered same if this close

    def _find_junctions(
        self, segments: list[TraceSegment]
    ) -> dict[Point, list[TraceSegment]]:
        """Build a map of shared endpoints → list of segments meeting there."""
        endpoint_map: dict[Point, list[TraceSegment]] = defaultdict(list)
        for seg in segments:
            # Round to tolerance bucket
            for pt in (seg.start, seg.end):
                bucket = Point(
                    round(pt.x / self.ENDPOINT_TOLERANCE) * self.ENDPOINT_TOLERANCE,
                    round(pt.y / self.ENDPOINT_TOLERANCE) * self.ENDPOINT_TOLERANCE,
                )
                endpoint_map[bucket].append(seg)
        return endpoint_map

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        copper_layers = [l for l in layers if l.is_copper and l.geometry is not None]
        if not copper_layers:
            return []

        trap_locations: list[tuple[float, float, float]] = []  # (x, y, angle)
        total_junctions = 0

        for layer in copper_layers:
            geo: GeometryData = layer.geometry  # type: ignore[assignment]
            if not geo.segments:
                continue

            junction_map = self._find_junctions(geo.segments)
            for bucket_pt, segs in junction_map.items():
                if len(segs) < 2:
                    continue
                # Check all pairs of segments at this junction
                for i in range(len(segs)):
                    for j in range(i + 1, len(segs)):
                        total_junctions += 1
                        angle = angle_between_segments(segs[i], segs[j], bucket_pt)
                        if angle < self.THRESHOLD_DEG:
                            trap_locations.append((bucket_pt.x, bucket_pt.y, angle))

        if not trap_locations:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="PASSED",
                message=f"No acid traps detected across {total_junctions} trace junctions.",
                measured=f"{total_junctions} junctions analyzed",
                required=f"All angles ≥ {self.THRESHOLD_DEG}°",
            )]

        worst_angle = min(t[2] for t in trap_locations)
        worst_x, worst_y = trap_locations[0][0], trap_locations[0][1]
        for t in trap_locations:
            if t[2] == worst_angle:
                worst_x, worst_y = t[0], t[1]

        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="FAILURE",
            message=f"{len(trap_locations)} acid trap(s) found. "
                    f"Worst angle: {worst_angle:.1f}° at ({worst_x:.2f}, {worst_y:.2f}) mm.",
            measured=f"{len(trap_locations)} trap(s), worst {worst_angle:.1f}°",
            required=f"All trace junctions ≥ {self.THRESHOLD_DEG}°",
            fix_suggestion="Route traces at 45° curves instead of sharp corners. "
                           "In KiCad: DRC → Interactive Router → use 45° mode. "
                           "In Altium: Route → Interactive Route Settings → 45° Miters.",
            violation_points=[(t[0], t[1]) for t in trap_locations[:50]],  # max 50 markers
        )]


# ── Copper Sliver Rule ────────────────────────────────────────────────────────

class CopperSliverRule(Rule):
    """
    Detect thin copper slivers between closely-spaced pads.
    Slivers peel off during thermal cycling and can bridge nets,
    causing short-circuits on assembled boards.
    """
    rule_id = "GEO-002"
    rule_name = "Copper Sliver Detection"
    category = "Geometry"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        copper_layers = [l for l in layers if l.is_copper and l.geometry is not None]
        if not copper_layers:
            return []

        slivers: list[tuple[float, float, float]] = []  # (x, y, gap_mm)
        min_gap = spec.min_soldermask_dam_mm  # use soldermask dam as proxy for sliver width

        for layer in copper_layers:
            geo: GeometryData = layer.geometry  # type: ignore[assignment]
            pads = geo.pads
            if len(pads) < 2:
                continue

            # Check all pairs — O(n²) capped at 500 pads to stay fast
            sample = pads[:500]
            for i in range(len(sample)):
                for j in range(i + 1, len(sample)):
                    p1, p2 = sample[i], sample[j]
                    center_dist = p1.center.distance_to(p2.center)
                    # Gap = center distance - sum of radii
                    r1 = p1.width_mm / 2.0
                    r2 = p2.width_mm / 2.0
                    gap = center_dist - r1 - r2
                    if 0 < gap < min_gap:
                        mx = (p1.center.x + p2.center.x) / 2
                        my = (p1.center.y + p2.center.y) / 2
                        slivers.append((mx, my, gap))

        if not slivers:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="PASSED",
                message="No copper slivers detected between pads.",
                required=f"All pad gaps ≥ {min_gap:.3f} mm",
            )]

        worst_gap = min(s[2] for s in slivers)
        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="FAILURE",
            message=f"{len(slivers)} potential copper sliver(s) detected. "
                    f"Smallest copper gap: {worst_gap:.3f}mm (minimum: {min_gap:.3f}mm).",
            measured=f"{worst_gap:.3f} mm (worst case)",
            required=f"≥ {min_gap:.3f} mm",
            fix_suggestion="Increase pad spacing or reduce pad size in your footprint library. "
                           "Ensure IPC-7351 compliant land patterns are used for fine-pitch components.",
            violation_points=[(s[0], s[1]) for s in slivers[:50]],
        )]


# ── Trace Spacing / Clearance Rule ────────────────────────────────────────────

class TraceSpacingRule(Rule):
    """
    Estimate minimum trace-to-trace clearance on copper layers.
    Uses sampled segment pairs for performance on large designs.
    """
    rule_id = "GEO-003"
    rule_name = "Trace-to-Trace Spacing"
    category = "Geometry"
    MAX_SEGMENT_PAIRS = 2000  # cap for performance

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        violations: list[Violation] = []
        copper_layers = [l for l in layers if l.is_copper and l.geometry is not None]
        if not copper_layers:
            return []

        for layer in copper_layers:
            geo: GeometryData = layer.geometry  # type: ignore[assignment]
            segs = [s for s in geo.segments if s.width_mm > 0]
            if len(segs) < 2:
                continue

            min_clearance = float("inf")
            worst_x, worst_y = 0.0, 0.0
            pairs_checked = 0

            # Sample pairs — prioritize checking short segments (likely dense areas)
            segs_sorted = sorted(segs, key=lambda s: s.length)[:100]

            for i in range(len(segs_sorted)):
                for j in range(i + 1, len(segs_sorted)):
                    if pairs_checked > self.MAX_SEGMENT_PAIRS:
                        break
                    s1, s2 = segs_sorted[i], segs_sorted[j]
                    # Skip adjacent segments (share endpoint)
                    if s1.start == s2.start or s1.start == s2.end or \
                       s1.end == s2.start or s1.end == s2.end:
                        continue

                    raw_dist = segment_to_segment_distance(s1, s2)
                    clearance = raw_dist - (s1.width_mm / 2.0) - (s2.width_mm / 2.0)

                    if clearance < min_clearance:
                        min_clearance = clearance
                        worst_x = (s1.start.x + s2.start.x) / 2
                        worst_y = (s1.start.y + s2.start.y) / 2
                    pairs_checked += 1
                if pairs_checked > self.MAX_SEGMENT_PAIRS:
                    break

            if min_clearance == float("inf"):
                continue

            if min_clearance < spec.min_trace_spacing_mm:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="FAILURE",
                    message=f"Minimum trace clearance {min_clearance:.3f}mm violates "
                            f"{spec.name} minimum of {spec.min_trace_spacing_mm:.3f}mm.",
                    layer=layer.layer_type.value,
                    measured=f"{min_clearance:.3f} mm",
                    required=f"≥ {spec.min_trace_spacing_mm:.3f} mm",
                    fix_suggestion=f"Increase trace-to-trace gap to at least "
                                   f"{spec.min_trace_spacing_mm:.3f}mm "
                                   f"({spec.min_trace_spacing_mm * 39.37:.1f} mil). "
                                   "Run DRC in KiCad / Altium with the correct net class rules.",
                    violation_points=[(worst_x, worst_y)],
                ))
            else:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="PASSED",
                    message=f"Estimated minimum trace clearance {min_clearance:.3f}mm meets spec.",
                    layer=layer.layer_type.value,
                    measured=f"{min_clearance:.3f} mm",
                    required=f"≥ {spec.min_trace_spacing_mm:.3f} mm",
                ))
        return violations


# ── Copper-to-Edge Clearance Rule ─────────────────────────────────────────────

class CopperEdgeClearanceRule(Rule):
    """
    Check that copper features don't come too close to the board edge.
    Copper within 0.3mm of the routed edge causes delamination during V-scoring.
    """
    rule_id = "GEO-004"
    rule_name = "Copper-to-Edge Clearance"
    category = "Geometry"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        outline_layers = [l for l in layers if l.layer_type == LayerType.BOARD_OUTLINE
                          and l.geometry is not None]
        copper_layers = [l for l in layers if l.is_copper and l.geometry is not None]

        if not outline_layers or not copper_layers:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="INFO",
                message="Cannot check copper-to-edge clearance without a board outline layer.",
                fix_suggestion="Include the board outline/edge-cuts layer in your file set.",
            )]

        # Get board outline bounding box
        outline_geo: GeometryData = outline_layers[0].geometry  # type: ignore[assignment]
        if not outline_geo.bounds:
            return []

        ox_min, oy_min, ox_max, oy_max = outline_geo.bounds
        min_edge = spec.min_copper_to_edge_mm
        violations: list[Violation] = []

        for layer in copper_layers:
            geo: GeometryData = layer.geometry  # type: ignore[assignment]
            too_close: list[tuple[float, float, float]] = []  # (x, y, dist)

            # Check all pad flash centers
            for pad in geo.pads:
                r = pad.width_mm / 2.0
                dist_to_edge = min(
                    pad.center.x - ox_min - r,
                    ox_max - pad.center.x - r,
                    pad.center.y - oy_min - r,
                    oy_max - pad.center.y - r,
                )
                if dist_to_edge < min_edge:
                    too_close.append((pad.center.x, pad.center.y, dist_to_edge))

            # Check trace segment endpoints
            for seg in geo.segments:
                for pt in (seg.start, seg.end):
                    r = seg.width_mm / 2.0
                    dist_to_edge = min(
                        pt.x - ox_min - r,
                        ox_max - pt.x - r,
                        pt.y - oy_min - r,
                        oy_max - pt.y - r,
                    )
                    if dist_to_edge < min_edge:
                        too_close.append((pt.x, pt.y, dist_to_edge))

            if too_close:
                worst = min(too_close, key=lambda t: t[2])
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="FAILURE",
                    message=f"{len(too_close)} copper feature(s) on {layer.layer_type.value} "
                            f"within {min_edge}mm of board edge. Worst: {worst[2]:.3f}mm.",
                    layer=layer.layer_type.value,
                    measured=f"{worst[2]:.3f} mm (worst)",
                    required=f"≥ {min_edge:.3f} mm from edge",
                    fix_suggestion="Move copper features away from the edge or add a 0.3mm keep-out "
                                   "zone in your CAD tool. Check 'Copper to board edge' in DRC settings.",
                    violation_points=[(t[0], t[1]) for t in too_close[:30]],
                ))
            else:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="PASSED",
                    message=f"All copper on {layer.layer_type.value} meets edge clearance spec.",
                    layer=layer.layer_type.value,
                    required=f"≥ {min_edge:.3f} mm from edge",
                ))

        return violations


# ── Soldermask Dam Rule ───────────────────────────────────────────────────────

class SoldermaskDamRule(Rule):
    """
    Check that soldermask dams between adjacent pads are not too thin.
    Thin dams collapse during reflow, bridging solder between pads.
    """
    rule_id = "GEO-005"
    rule_name = "Soldermask Dam Width"
    category = "Soldermask"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        mask_layers = [l for l in layers
                       if l.layer_type in (LayerType.TOP_SOLDERMASK, LayerType.BOTTOM_SOLDERMASK)
                       and l.geometry is not None]
        if not mask_layers:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="INFO",
                message="No soldermask layers detected — skipping dam check.",
                fix_suggestion="Include soldermask layers in your Gerber export for full DFM coverage.",
            )]

        thin_dams: list[tuple[float, float, float]] = []
        min_dam = spec.min_soldermask_dam_mm

        for layer in mask_layers:
            geo: GeometryData = layer.geometry  # type: ignore[assignment]
            pads = geo.pads[:300]  # cap for performance
            for i in range(len(pads)):
                for j in range(i + 1, len(pads)):
                    p1, p2 = pads[i], pads[j]
                    center_dist = p1.center.distance_to(p2.center)
                    gap = center_dist - (p1.width_mm / 2.0) - (p2.width_mm / 2.0)
                    if 0 < gap < min_dam:
                        mx = (p1.center.x + p2.center.x) / 2
                        my = (p1.center.y + p2.center.y) / 2
                        thin_dams.append((mx, my, gap))

        if not thin_dams:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="PASSED",
                message="All soldermask dams meet minimum width requirements.",
                required=f"≥ {min_dam:.3f} mm",
            )]

        worst = min(thin_dams, key=lambda t: t[2])
        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="WARNING",
            message=f"{len(thin_dams)} thin soldermask dam(s) detected. "
                    f"Narrowest: {worst[2]:.3f}mm (min {min_dam:.3f}mm).",
            measured=f"{worst[2]:.3f} mm",
            required=f"≥ {min_dam:.3f} mm",
            fix_suggestion="Reduce soldermask expansion on fine-pitch pads, "
                           "or use NSMD (Non-Solder Mask Defined) land patterns for BGAs.",
            violation_points=[(t[0], t[1]) for t in thin_dams[:30]],
        )]


# ── Silkscreen-over-Pad Rule ──────────────────────────────────────────────────

class SilkscreenOverPadRule(Rule):
    """
    Silkscreen ink printed over a solderable pad prevents solder adhesion
    and causes component placement failures.
    """
    rule_id = "GEO-006"
    rule_name = "Silkscreen Over Pad"
    category = "Silkscreen"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        silk_layers = [l for l in layers
                       if l.layer_type in (LayerType.TOP_SILKSCREEN, LayerType.BOTTOM_SILKSCREEN)
                       and l.geometry is not None]
        copper_layers = [l for l in layers if l.is_copper and l.geometry is not None]

        if not silk_layers or not copper_layers:
            return []

        overlaps: list[tuple[float, float]] = []
        clearance = spec.min_soldermask_clearance_mm

        for silk_layer in silk_layers:
            silk_geo: GeometryData = silk_layer.geometry  # type: ignore[assignment]
            for copper_layer in copper_layers:
                cu_geo: GeometryData = copper_layer.geometry  # type: ignore[assignment]
                # Check if any silk flash is within clearance of any copper pad
                for silk_pad in silk_geo.pads[:200]:
                    for cu_pad in cu_geo.pads[:200]:
                        dist = silk_pad.center.distance_to(cu_pad.center)
                        combined_r = (silk_pad.width_mm + cu_pad.width_mm) / 2.0
                        if dist < combined_r + clearance:
                            overlaps.append((silk_pad.center.x, silk_pad.center.y))
                            break

        if not overlaps:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="PASSED",
                message="No silkscreen-over-pad violations detected.",
            )]

        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="WARNING",
            message=f"{len(overlaps)} silkscreen element(s) overlap copper pads.",
            measured=f"{len(overlaps)} overlap(s)",
            required="No silkscreen on solderable pads",
            fix_suggestion="Move reference designators off pads. In KiCad: "
                           "Edit Footprints → move F.Fab/B.Fab text away from pad areas.",
            violation_points=overlaps[:30],
        )]


# ── Via Drill Spacing Rule ────────────────────────────────────────────────────

class ViaDrillSpacingRule(Rule):
    """Ensure via holes are spaced far enough apart to prevent drill breakout."""
    rule_id = "GEO-007"
    rule_name = "Via-to-Via Drill Spacing"
    category = "Drill"

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        drill_layers = [l for l in layers if l.is_drill and l.drill_holes]
        if not drill_layers:
            return []

        min_spacing = spec.min_drill_diameter_mm  # same-order-of-magnitude rule
        too_close: list[tuple[float, float, float]] = []

        for layer in drill_layers:
            holes = layer.drill_holes[:500]
            for i in range(len(holes)):
                for j in range(i + 1, len(holes)):
                    h1, h2 = holes[i], holes[j]
                    dist = math.hypot(h1.x_mm - h2.x_mm, h1.y_mm - h2.y_mm)
                    edge_gap = dist - (h1.diameter_mm / 2.0) - (h2.diameter_mm / 2.0)
                    if edge_gap < min_spacing:
                        too_close.append(
                            ((h1.x_mm + h2.x_mm) / 2, (h1.y_mm + h2.y_mm) / 2, edge_gap)
                        )

        if not too_close:
            return [Violation(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                category=self.category,
                severity="PASSED",
                message="Via/hole spacing meets minimum drill-to-drill clearance.",
            )]

        worst = min(too_close, key=lambda t: t[2])
        return [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="WARNING",
            message=f"{len(too_close)} hole pair(s) with drill-to-drill gap < {min_spacing}mm. "
                    f"Worst: {worst[2]:.3f}mm.",
            measured=f"{worst[2]:.3f} mm",
            required=f"≥ {min_spacing:.3f} mm",
            fix_suggestion="Increase via-to-via spacing. For dense BGA breakouts, "
                           "consider using buried/blind vias if your manufacturer supports them.",
            violation_points=[(t[0], t[1]) for t in too_close[:30]],
        )]


# ── Copper Pour Island Rule ───────────────────────────────────────────────────

class CopperPourIslandRule(Rule):
    """
    Detect isolated copper islands — copper that isn't connected to any trace or pad.
    Islands create unintended antenna effects and can cause EMI issues.
    """
    rule_id = "GEO-008"
    rule_name = "Isolated Copper Island Check"
    category = "Copper"

    MIN_ISLAND_AREA = 1.0  # mm² — smaller than this and it's likely an island

    def check(self, layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
        copper_layers = [l for l in layers if l.is_copper and l.geometry is not None]
        if not copper_layers:
            return []

        violations: list[Violation] = []
        for layer in copper_layers:
            geo: GeometryData = layer.geometry  # type: ignore[assignment]

            # Find pads that are not close to any trace endpoint (likely isolated)
            isolated = []
            for pad in geo.pads:
                r = pad.width_mm / 2.0
                connected = any(
                    seg.start.distance_to(pad.center) < r * 2 or
                    seg.end.distance_to(pad.center) < r * 2
                    for seg in geo.segments[:500]
                )
                if not connected and pad.width_mm * pad.height_mm > self.MIN_ISLAND_AREA:
                    isolated.append(pad)

            if isolated:
                violations.append(Violation(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    category=self.category,
                    severity="WARNING",
                    message=f"{len(isolated)} potentially isolated copper pad(s) on "
                            f"{layer.layer_type.value}.",
                    layer=layer.layer_type.value,
                    measured=f"{len(isolated)} island(s)",
                    fix_suggestion="Connect copper islands to a net (usually GND) with a via or trace, "
                                   "or remove them. Floating copper causes EMI antenna effects.",
                    violation_points=[(p.center.x, p.center.y) for p in isolated[:20]],
                ))

        return violations if violations else [Violation(
            rule_id=self.rule_id,
            rule_name=self.rule_name,
            category=self.category,
            severity="PASSED",
            message="No isolated copper islands detected.",
        )]






