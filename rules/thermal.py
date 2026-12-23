"""VeraCore AI IPC-2221 Thermal Compliance Engine.

Calculates the maximum current capacity (I) of PCB traces based on trace width,
copper thickness, and allowable temperature rise.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from core.models import Violation

if TYPE_CHECKING:
    from core.models import LayerData, ManufacturerSpec

def check_thermal_capacity(layers: list[LayerData], spec: ManufacturerSpec) -> list[Violation]:
    """Evaluates trace widths against current capacity requirements."""
    violations: list[Violation] = []
    
    # Constants for IPC-2221
    # k=0.048 for external, 0.024 for internal
    # Temp rise (dT) set to 10°C (conservative standard)
    k = 0.048 
    dt = 10.0
    # Copper thickness (1oz = 1.378 mils)
    thickness_mils = 1.378
    
    for layer in layers:
        if not hasattr(layer, 'paths'):
            continue
            
        for path in layer.paths:
            width_mm = getattr(path, 'width', 0.15)
            width_mils = width_mm * 39.37
            
            # Area (A) = Width * Thickness
            area_mils2 = width_mils * thickness_mils
            
            # I = k * (dT^0.44) * (A^0.725)
            max_current = k * (dt**0.44) * (area_mils2**0.725)
            
            # Assume a baseline safety requirement of 0.5A for general signal traces
            # If the trace is smaller than the required width for 0.5A, flag it.
            if max_current < 0.5:
                violations.append(
                    Violation(
                        rule_id="THERM-001",
                        rule_name="Trace Thermal Under-Capacity",
                        category="Thermal",
                        severity="WARNING",
                        layer=layer.filename,
                        message=f"Trace width ({width_mm:.2f}mm) is too thin for high-current applications. Max capacity: {max_current:.2f}A. Suggested: >0.25mm for 0.5A current.",
                        fix_suggestion="Increase trace width to at least 0.25mm or use a copper pour for high-current paths."
                    )
                )
    return violations








