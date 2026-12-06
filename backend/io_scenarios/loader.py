"""Cargador/validador JSON de escenarios INEGI-ARPTP.

Esquema (``schema_version`` = 1)::

    {
      "id": str, "name": str, "level": int, "description": str, "seed": int,
      "params": {"v_cam": float, "t_cruce": {"recto", "giro90", "retorno180"},
                 "T_max": float, "depot": <vertex id>, "return_to_depot": bool},
      "vertices": [{"id", "x", "y", "kind"}],
      "arcs": [{"id", "u", "v", "d", "theta" in N|S|E|O, "rho", "t_serv",
                "transitable", "kind", "street", "label"}],
      "required": [<arc id>, ...],          # R (orden = bit de la máscara)
      "blocked_streets": [...], "meta": {...}
    }
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCENARIO_DIR = Path(__file__).resolve().parent
SCENARIO_NAMES = (
    "nivel1_ageb_regular",
    "nivel2_ageb_upm",
    "nivel3_ageb_denso",
    "control_infactible",
)


class ScenarioError(ValueError):
    pass


def validate_scenario(data: dict[str, Any]) -> dict[str, Any]:
    for key in ("id", "params", "vertices", "arcs", "required", "seed"):
        if key not in data:
            raise ScenarioError(f"Falta la llave obligatoria '{key}'")
    p = data["params"]
    for key in ("v_cam", "T_max", "depot"):
        if key not in p:
            raise ScenarioError(f"Falta params.{key}")
    if p["v_cam"] <= 0 or p["T_max"] <= 0:
        raise ScenarioError("v_cam y T_max deben ser positivos")
    vids = {v["id"] for v in data["vertices"]}
    if len(vids) != len(data["vertices"]):
        raise ScenarioError("IDs de vértice duplicados")
    if p["depot"] not in vids:
        raise ScenarioError("El depósito no es un vértice")
    aids = set()
    for a in data["arcs"]:
        if a["id"] in aids:
            raise ScenarioError(f"Arco duplicado {a['id']}")
        aids.add(a["id"])
        if a["u"] not in vids or a["v"] not in vids:
            raise ScenarioError(f"Arco {a['id']} con extremo inexistente")
        if a["theta"] not in ("N", "S", "E", "O"):
            raise ScenarioError(f"Arco {a['id']}: theta inválido {a['theta']!r}")
        if a["d"] <= 0 or a.get("rho", 0) < 0 or a.get("t_serv", 0) < 0:
            raise ScenarioError(f"Arco {a['id']}: atributos negativos")
    if len(set(data["required"])) != len(data["required"]):
        raise ScenarioError("Frentes requeridos duplicados")
    missing = [r for r in data["required"] if r not in aids]
    if missing:
        raise ScenarioError(f"Frentes requeridos inexistentes: {missing}")
    if len(data["required"]) > 62:
        raise ScenarioError("k > 62 no soportado por la máscara de bits")
    return data


def load_scenario(name_or_path: str | Path) -> dict[str, Any]:
    """Carga por nombre (p. ej. ``"nivel1_ageb_regular"``) o por ruta a un .json."""
    path = Path(name_or_path)
    if not path.suffix:
        path = SCENARIO_DIR / f"{name_or_path}.json"
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return validate_scenario(data)


def list_scenarios() -> list[str]:
    return [n for n in SCENARIO_NAMES if (SCENARIO_DIR / f"{n}.json").exists()]
