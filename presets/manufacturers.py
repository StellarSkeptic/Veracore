"""Manufacturer DFM specifications.

Specifications collected from publicly published capability sheets.
All measurements are in millimeters.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ManufacturerSpec:
    """DFM capability sheet for a single PCB manufacturer / class."""
    name: str
    code: str
    description: str

    # Board geometry
    max_board_size_mm: float          # max dimension on either edge
    min_board_size_mm: float          # min dimension on either edge

    # Copper
    min_trace_width_mm: float
    min_trace_spacing_mm: float
    min_copper_to_edge_mm: float

    # Drill / via
    min_drill_diameter_mm: float
    min_via_diameter_mm: float
    min_annular_ring_mm: float
    max_aspect_ratio: float           # board thickness ÷ drill diameter

    # Soldermask
    min_soldermask_dam_mm: float
    min_soldermask_clearance_mm: float

    # Silkscreen
    min_silkscreen_width_mm: float
    min_silkscreen_height_mm: float

    # Process
    typical_board_thickness_mm: float = 1.6
    layer_count_supported: tuple[int, ...] = (1, 2, 4, 6, 8)

    # Pricing hint (USD per cm² very rough order-of-magnitude)
    cost_per_cm2_usd: float = 0.05

    notes: str = ""


# ── Presets — values from public manufacturer capability sheets ───────────────
JLCPCB = ManufacturerSpec(
    name="JLCPCB Standard",
    code="jlcpcb",
    description="Most common low-cost prototype service. 1-6 layer FR4.",
    max_board_size_mm=400.0,
    min_board_size_mm=10.0,
    min_trace_width_mm=0.127,        # 5 mil
    min_trace_spacing_mm=0.127,
    min_copper_to_edge_mm=0.3,
    min_drill_diameter_mm=0.3,
    min_via_diameter_mm=0.4,
    min_annular_ring_mm=0.13,
    max_aspect_ratio=8.0,
    min_soldermask_dam_mm=0.1,
    min_soldermask_clearance_mm=0.1,
    min_silkscreen_width_mm=0.153,
    min_silkscreen_height_mm=1.0,
    cost_per_cm2_usd=0.04,
    notes="Standard FR4-1, 1oz copper. Stricter rules apply for HDI orders.",
)

PCBWAY = ManufacturerSpec(
    name="PCBWay Standard",
    code="pcbway",
    description="Premium prototype manufacturer. Tighter spec than JLCPCB.",
    max_board_size_mm=500.0,
    min_board_size_mm=6.0,
    min_trace_width_mm=0.1,           # 4 mil
    min_trace_spacing_mm=0.1,
    min_copper_to_edge_mm=0.2,
    min_drill_diameter_mm=0.2,
    min_via_diameter_mm=0.3,
    min_annular_ring_mm=0.1,
    max_aspect_ratio=10.0,
    min_soldermask_dam_mm=0.09,
    min_soldermask_clearance_mm=0.09,
    min_silkscreen_width_mm=0.15,
    min_silkscreen_height_mm=0.8,
    cost_per_cm2_usd=0.06,
    notes="Up to 32 layers. HDI, flex, rigid-flex available.",
)

OSHPARK = ManufacturerSpec(
    name="OSH Park (4 Layer)",
    code="oshpark",
    description="Boutique US manufacturer — purple boards. Premium quality.",
    max_board_size_mm=355.6,          # 14 in
    min_board_size_mm=5.0,
    min_trace_width_mm=0.127,
    min_trace_spacing_mm=0.127,
    min_copper_to_edge_mm=0.381,      # 15 mil
    min_drill_diameter_mm=0.254,      # 10 mil
    min_via_diameter_mm=0.381,
    min_annular_ring_mm=0.127,
    max_aspect_ratio=8.0,
    min_soldermask_dam_mm=0.1,
    min_soldermask_clearance_mm=0.1,
    min_silkscreen_width_mm=0.152,
    min_silkscreen_height_mm=0.81,
    cost_per_cm2_usd=0.155,           # ~$10/in² for 4 layer
    notes="Made in USA. Free shipping. Set of 3 boards minimum.",
)

IPC_2221_CLASS_2 = ManufacturerSpec(
    name="IPC-2221 Class 2",
    code="ipc2",
    description="Industry standard for general electronics (commercial-grade).",
    max_board_size_mm=600.0,
    min_board_size_mm=5.0,
    min_trace_width_mm=0.15,
    min_trace_spacing_mm=0.15,
    min_copper_to_edge_mm=0.5,
    min_drill_diameter_mm=0.3,
    min_via_diameter_mm=0.45,
    min_annular_ring_mm=0.15,
    max_aspect_ratio=8.0,
    min_soldermask_dam_mm=0.1,
    min_soldermask_clearance_mm=0.1,
    min_silkscreen_width_mm=0.18,
    min_silkscreen_height_mm=1.0,
    cost_per_cm2_usd=0.08,
    notes="Generic industry standard. Most common spec for consumer electronics.",
)

IPC_2221_CLASS_3 = ManufacturerSpec(
    name="IPC-2221 Class 3",
    code="ipc3",
    description="High-reliability (medical, aerospace, defense).",
    max_board_size_mm=600.0,
    min_board_size_mm=5.0,
    min_trace_width_mm=0.2,
    min_trace_spacing_mm=0.2,
    min_copper_to_edge_mm=0.75,
    min_drill_diameter_mm=0.4,
    min_via_diameter_mm=0.6,
    min_annular_ring_mm=0.2,
    max_aspect_ratio=6.0,
    min_soldermask_dam_mm=0.13,
    min_soldermask_clearance_mm=0.13,
    min_silkscreen_width_mm=0.2,
    min_silkscreen_height_mm=1.27,
    cost_per_cm2_usd=0.25,
    notes="Mission-critical electronics. Strictest spacing and reliability rules.",
)


PRESETS: dict[str, ManufacturerSpec] = {
    JLCPCB.code: JLCPCB,
    PCBWAY.code: PCBWAY,
    OSHPARK.code: OSHPARK,
    IPC_2221_CLASS_2.code: IPC_2221_CLASS_2,
    IPC_2221_CLASS_3.code: IPC_2221_CLASS_3,
}


def get_preset(code: str) -> ManufacturerSpec:
    return PRESETS.get(code, IPC_2221_CLASS_2)


def list_presets() -> list[ManufacturerSpec]:
    return list(PRESETS.values())



