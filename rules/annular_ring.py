"""VeraCore AI Annular Ring Integrity Verification Engine.

Computes exact remaining copper margins between drill hit centers and landing pad geometries
to prevent manufacturing pad breakouts.
"""
from __future__ import annotations
import math
from typing import TYPE_CHECKING

from core.models import Violation, Severity

if TYPE_CHECKING:
    from core.models import LayerData, ManufacturerSpec

def check_annular_rings(layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
    """Cross-references drill hole coordinate frames against copper pads to ensure structural ring widths."""
    violations: list[Violation] = []
    
    # Extract standard manufacturing tolerance threshold
    min_ring_allowed = getattr(spec, "min_annular_ring_mm", 0.15)
    
    # Separate drill layers from copper layers
    copper_layers = [l for l in layers if getattr(l, 'is_copper', False) or 'gtl' in l.filename.lower() or 'gbl' in l.filename.lower()]
    drill_layers = [l for l in layers if 'drl' in l.filename.lower() or 'xln' in l.filename.lower() or getattr(l, 'hole_count', 0) > 0]
    
    if not drill_layers or not copper_layers:
        return violations # Missing cross-reference context data to evaluate rings

    for d_layer in drill_layers:
        # Extract drill hit array; handle custom attribute definitions
        drills = getattr(d_layer, 'flashes', []) if hasattr(d_layer, 'geometry') else []
        if not drills and hasattr(d_layer, 'holes'):
            drills = d_layer.holes
        if not drills:
            continue

        for c_layer in copper_layers:
            pads = getattr(c_layer, 'flashes', []) if hasattr(c_layer, 'geometry') else []
            if not pads and hasattr(c_layer, 'flashes'):
                pads = c_layer.flashes
            if not pads:
                continue

            for d_idx, drill in enumerate(drills):
                dx = getattr(drill, 'x', 0.0)
                dy = getattr(drill, 'y', 0.0)
                d_diam = getattr(drill, 'diameter', getattr(drill, 'tool_size', 0.30))
                
                best_match_pad = None
                max_containment = -float('inf')
                
                # Find the target structural pad encompassing this drill location
                for pad in pads:
                    px = getattr(pad, 'x', 0.0)
                    py = getattr(pad, 'y', 0.0)
                    p_diam = getattr(pad, 'diameter', 0.60)
                    
                    # Calculate center-to-center distance offset
                    center_dist = math.hypot(dx - px, dy - py)
                    
                    # Check if drill hits inside the boundary radius of the copper pad
                    if center_dist < (p_diam / 2.0):
                        # Track the most concentric pad match
                        containment_metric = (p_diam / 2.0) - center_dist
                        if containment_metric > max_containment:
                            max_containment = containment_metric
                            best_match_pad = (pad, px, py, p_diam, center_dist)
                
                if best_match_pad:
                    pad_obj, px, py, p_diam, center_dist = best_match_pad
                    
                    # Compute actual remaining ring width on the worst-case side due to drill shift
                    actual_ring_width = (p_diam / 2.0) - (center_dist + (d_diam / 2.0))
                    
                    if actual_ring_width < min_ring_allowed:
                        violations.append(
                            Violation(
                                rule_id="RING-001",
                                rule_name="Insufficient Annular Ring",
                                category="Annular Ring",
                                severity="FAILURE" if actual_ring_width <= 0.05 else "WARNING",
                                layer=c_layer.filename,
                                message=(f"Drill bit size {d_diam:.2f}mm at ({dx:.3f}, {dy:.3f}) is misaligned or "
                                         f"under-sized relative to copper pad diameter {p_diam:.2f}mm at ({px:.3f}, {py:.3f}). "
                                         f"Calculated ring margin: {actual_ring_width:.3f}mm, Required: {min_ring_allowed:.3f}mm."),
                                fix_suggestion="Increase the diameter of the outer copper land pad or downsize the drill bit tracking index tool."
                            )
                        )
                        
    return violations




