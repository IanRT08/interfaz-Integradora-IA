"""Capa de E/S de escenarios (JSON) de INEGI-ARPTP. No depende de solver_core."""
from .generator import BUILDERS, SEEDS, build_scaling, crude_time_lb, write_json
from .loader import SCENARIO_DIR, SCENARIO_NAMES, ScenarioError, list_scenarios, load_scenario, validate_scenario

__all__ = [
    "BUILDERS",
    "SEEDS",
    "build_scaling",
    "crude_time_lb",
    "write_json",
    "SCENARIO_DIR",
    "SCENARIO_NAMES",
    "ScenarioError",
    "list_scenarios",
    "load_scenario",
    "validate_scenario",
]
