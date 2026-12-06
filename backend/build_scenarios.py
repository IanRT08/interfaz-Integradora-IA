"""Construye y calibra los 4 escenarios JSON reproducibles de INEGI-ARPTP.

Capa de orquestación: usa ``io_scenarios.generator`` (topología con semilla fija)
y ``solver_core`` para calibrar T_max a partir de las rutas óptimas sin
restricción de tiempo (tau*_p para cada perfil p):

  * nivel1 (holgado):  T_max = 2.00 * max_p tau*_p
  * nivel2 (ajustado): T_max = 1.05 * max_p tau*_p   (todas las rutas óptimas siguen
                       siendo factibles, pero la poda temporal ya actúa)
  * nivel3 (estricto): T_max = 1.02 * min_p tau*_p   (restricción activa para los
                       perfiles cuya ruta óptima libre es más lenta)
  * control:           T_max = 0.5 * sum_{e in R}(d/v_cam + t_serv) + frente bloqueado

Uso:  python backend/build_scenarios.py
"""
from __future__ import annotations

import copy
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from io_scenarios import SCENARIO_DIR, write_json  # noqa: E402
from io_scenarios.generator import build_control_infactible, build_nivel1, build_nivel2, build_nivel3  # noqa: E402
from solver_core import PROFILES, DirectedMultigraph, SearchProblem, astar_inegi_dom  # noqa: E402


def free_taus(scn: dict) -> dict[str, float]:
    s = copy.deepcopy(scn)
    s["params"]["T_max"] = 1e9
    g = DirectedMultigraph.from_dict(s)
    out = {}
    for p in PROFILES:
        r = astar_inegi_dom(SearchProblem(g, p))
        assert r.found, (scn["id"], p, r.status)
        out[p] = r.tau
    return out


def ceil1(x: float) -> float:
    return math.ceil(x * 10.0) / 10.0


def main() -> None:
    plan = [
        (build_nivel1, lambda t: 2.00 * max(t.values()), "holgado"),
        (build_nivel2, lambda t: 1.05 * max(t.values()), "ajustado"),
        (build_nivel3, lambda t: 1.015 * max(t.values()), "estricto"),
    ]
    for builder, rule, label in plan:
        scn = builder()
        taus = free_taus(scn)
        scn["params"]["T_max"] = ceil1(rule(taus))
        scn["meta"]["T_max_rule"] = label
        scn["meta"]["tau_free_by_profile"] = {k: round(v, 4) for k, v in taus.items()}
        p = write_json(scn, SCENARIO_DIR / f"{scn['id']}.json")
        print(f"{scn['id']:22s} |V|={scn['meta']['n_vertices']:3d} k={scn['meta']['k']:2d} "
              f"T_max={scn['params']['T_max']} ({label}) tau*={taus} -> {p.name}")
    scn = build_control_infactible()
    p = write_json(scn, SCENARIO_DIR / f"{scn['id']}.json")
    print(f"{scn['id']:22s} |V|={scn['meta']['n_vertices']:3d} k={scn['meta']['k']:2d} T_max={scn['params']['T_max']} -> {p.name}")


if __name__ == "__main__":
    main()
