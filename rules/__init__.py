from __future__ import annotations

import importlib
from .base import Rule

# Dynamically gather all valid rules from the submodules to bypass naming mismatches entirely
ALL_RULES: list[type[Rule]] = []

submodules = [".board_rules", ".copper_rules", ".drill_rules", ".geometry_rules"]

for sub in submodules:
    try:
        mod = importlib.import_module(sub, package="rules")
        for attr_name in dir(mod):
            attr = getattr(mod, attr_name)
            if isinstance(attr, type) and issubclass(attr, Rule) and attr is not Rule:
                if attr not in ALL_RULES:
                    ALL_RULES.append(attr)
    except Exception:
        pass





