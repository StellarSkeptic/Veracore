"""Base rule abstraction."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.models import LayerData, Violation
    from presets.manufacturers import ManufacturerSpec


class Rule(ABC):
    """Abstract base for all DFM rule checks."""
    rule_id: str = ""
    rule_name: str = ""
    category: str = "General"

    @abstractmethod
    def check(
        self,
        layers: list["LayerData"],
        spec: "ManufacturerSpec",
    ) -> list["Violation"]:
        """Run the rule and return zero or more Violations."""
        raise NotImplementedError













