"""Auto-detect PCB layer type from filename heuristics."""
from __future__ import annotations

import re
from .models import LayerType


# Match common Gerber file naming conventions used by KiCad, Eagle, Altium,
# Allegro, OrCAD, Diptrace, EasyEDA and most CAM exports.
# Order matters — check most specific patterns first.
_PATTERNS: list[tuple[re.Pattern, LayerType]] = [
    # Drill files (extension match)
    (re.compile(r"\.(drl|xln|drill|tap)$", re.I), LayerType.DRILL),
    (re.compile(r"(drill|excellon|np[tp]h)", re.I), LayerType.DRILL),

    # Board outline / mechanical
    (re.compile(r"(outline|edge[._-]?cuts?|mechanical|profile|\.gko$|\.gm1$)", re.I), LayerType.BOARD_OUTLINE),

    # ── Bottom side first (more specific keyword like "bottom" or "bot") ──────
    (re.compile(r"(bot(tom)?[._-]?paste|b[._-]?paste|\.gbp$)", re.I), LayerType.BOTTOM_PASTE),
    (re.compile(r"(bot(tom)?[._-]?silk|bot(tom)?[._-]?silkscreen|b[._-]?silk|\.gbo$)", re.I), LayerType.BOTTOM_SILKSCREEN),
    (re.compile(r"(bot(tom)?[._-]?(mask|soldermask)|b[._-]?(mask|soldermask)|\.gbs$)", re.I), LayerType.BOTTOM_SOLDERMASK),
    (re.compile(r"(bot(tom)?[._-]?(cu|copper)|b[._-]?(cu|copper)|\.gbl$)", re.I), LayerType.BOTTOM_COPPER),

    # ── Top side ─────────────────────────────────────────────────────────────
    (re.compile(r"(top[._-]?paste|f[._-]?paste|\.gtp$)", re.I), LayerType.TOP_PASTE),
    (re.compile(r"(top[._-]?silk|top[._-]?silkscreen|f[._-]?silk|\.gto$)", re.I), LayerType.TOP_SILKSCREEN),
    (re.compile(r"(top[._-]?(mask|soldermask)|f[._-]?(mask|soldermask)|\.gts$)", re.I), LayerType.TOP_SOLDERMASK),
    (re.compile(r"(top[._-]?(cu|copper)|f[._-]?(cu|copper)|\.gtl$)", re.I), LayerType.TOP_COPPER),

    # ── Generic (no top/bot indicator) ───────────────────────────────────────
    (re.compile(r"(silkscreen|silk)", re.I), LayerType.TOP_SILKSCREEN),
    (re.compile(r"(soldermask|mask)", re.I), LayerType.TOP_SOLDERMASK),
    (re.compile(r"(paste)", re.I), LayerType.TOP_PASTE),

    # Inner layers
    (re.compile(r"(in\d+[._-]?cu|inner|\.g\dl$)", re.I), LayerType.INNER_COPPER),
]


def detect_layer_type(filename: str) -> LayerType:
    """Detect the PCB layer type from a filename."""
    name = filename.lower()
    for pattern, layer_type in _PATTERNS:
        if pattern.search(name):
            return layer_type
    # Generic .gbr without identifiable suffix → assume top copper
    if name.endswith(".gbr") or name.endswith(".ger"):
        return LayerType.TOP_COPPER
    return LayerType.UNKNOWN



