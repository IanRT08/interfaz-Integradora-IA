"""Métricas de ejecución de INEGI-ARPTP.

* Reloj monotónico ``time.perf_counter_ns()`` separando ``t_pre_ms`` (construcción
  del multigrafo, G_und, Floyd-Warshall y tablas heurísticas) y ``t_busq_ms``
  (búsqueda propiamente dicha).
* Contadores n_exp, n_gen, n_dom, n_tim, open_max, cache_hit_rate.
* Estadísticas de ruta: distancia total, giros de 90°, retornos de 180°, riesgo
  acumulado, tau final.
* Factor de ramificación efectivo b* resuelto por bisección (tol = 1e-6) sobre
      N_exp + 1 = sum_{i=0..d} (b*)^i
"""
from __future__ import annotations

import gc
import math
import time
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from solver_core import STATUS_OK, DirectedMultigraph, SearchProblem, SearchResult, solve
from solver_core.model import BOT, TURN_TABLE, TurnKind, get_profile, step_cost, step_time


class Stopwatch:
    """Cronómetro monotónico en nanosegundos."""

    __slots__ = ("_t0",)

    def __init__(self) -> None:
        self._t0 = time.perf_counter_ns()

    def lap_ns(self) -> int:
        t = time.perf_counter_ns()
        dt = t - self._t0
        self._t0 = t
        return dt


def effective_branching_factor(n_exp: int, depth: int, tol: float = 1e-6) -> float | None:
    """Resuelve N_exp + 1 = sum_{i=0..d} b^i por bisección (tolerancia ``tol``)."""
    if depth <= 0 or n_exp < 0:
        return None
    target = n_exp + 1.0

    def poly(b: float) -> float:
        s = 0.0
        for _ in range(depth + 1):  # Horner: 1 + b(1 + b(1 + ...)); inf si desborda
            s = s * b + 1.0
        return s

    lo, hi = 0.0, max(1.0, target)
    if poly(lo) >= target:  # target <= 1
        return 0.0
    while poly(hi) < target:
        hi *= 2.0
    while (hi - lo) > tol or abs(poly(0.5 * (lo + hi)) - target) > tol * target:
        mid = 0.5 * (lo + hi)
        if mid == lo or mid == hi:
            break
        if poly(mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def route_statistics(graph: DirectedMultigraph, path: list[int], profile=None) -> dict[str, Any]:
    """Recalcula de forma independiente las estadísticas de una ruta (lista de índices de arco)."""
    w = get_profile(profile) if profile is not None else None
    d_in = BOT
    v = graph.depot
    served = 0
    dist = risk = tau = cost = 0.0
    t90 = t180 = 0
    for ai in path:
        a = graph.arcs[ai]
        if a.u != v:
            raise ValueError(f"Ruta discontinua en arco {a.id}")
        if not a.transitable:
            raise ValueError(f"Ruta usa arco bloqueado {a.id}")
        censar = bool(a.mask_bit) and not (served & a.mask_bit)
        if censar:
            served |= a.mask_bit
        kind = TURN_TABLE[d_in][a.theta]
        t90 += kind == TurnKind.TURN_90
        t180 += kind == TurnKind.UTURN_180
        dist += a.d
        risk += a.rho
        tau += step_time(graph.v_cam, graph.crossing, a.d, a.t_serv, censar, d_in, a.theta)
        if w is not None:
            cost += step_cost(w, a.d, a.t_serv, censar, d_in, a.theta, a.rho)
        d_in = a.theta
        v = a.v
    return {
        "distance_m": dist,
        "turns_90": t90,
        "returns_180": t180,
        "turns_total": t90 + t180,
        "risk": risk,
        "tau_min": tau,
        "cost": cost if w is not None else None,
        "all_served": served == graph.full_mask,
        "ends_at_depot": v == graph.depot,
    }


@dataclass
class RunMetrics:
    scenario: str
    algorithm: str
    profile: str
    status: str
    cost: float | None
    t_pre_ms: float
    t_busq_ms: float
    n_exp: int
    n_gen: int
    n_dom: int
    n_tim: int
    open_max: int
    cache_hit_rate: float | None
    distance_m: float | None
    turns_90: int | None
    returns_180: int | None
    risk: float | None
    tau_min: float | None
    T_max: float
    depth: int
    b_star: float | None
    h_root: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_instance(
    scenario: Mapping[str, Any],
    algorithm: str,
    profile: str = "menos_vueltas",
    *,
    record_trace: bool = False,
    timeout_s: float | None = 30.0,
) -> tuple[RunMetrics, SearchResult]:
    """Ejecuta una corrida completa midiendo t_pre y t_busq por separado."""
    sw = Stopwatch()
    graph = DirectedMultigraph.from_dict(scenario)
    problem = SearchProblem(graph, profile)
    t_pre_ns = sw.lap_ns()
    sw_b = Stopwatch()
    res = solve(problem, algorithm, record_trace=record_trace, timeout_s=timeout_s)
    t_busq_ns = sw_b.lap_ns()

    stats = route_statistics(graph, res.path, profile) if res.status == STATUS_OK else None
    b = effective_branching_factor(res.n_exp, res.depth) if res.status == STATUS_OK else None
    m = RunMetrics(
        scenario=str(scenario.get("id", "?")),
        algorithm=algorithm,
        profile=profile if isinstance(profile, str) else profile.name,
        status=res.status,
        cost=res.cost,
        t_pre_ms=t_pre_ns / 1e6,
        t_busq_ms=t_busq_ns / 1e6,
        n_exp=res.n_exp,
        n_gen=res.n_gen,
        n_dom=res.n_dom,
        n_tim=res.n_tim,
        open_max=res.open_max,
        cache_hit_rate=res.cache_hit_rate,
        distance_m=stats["distance_m"] if stats else None,
        turns_90=stats["turns_90"] if stats else None,
        returns_180=stats["returns_180"] if stats else None,
        risk=stats["risk"] if stats else None,
        tau_min=res.tau,
        T_max=graph.T_max,
        depth=res.depth,
        b_star=b,
        h_root=res.h_root if math.isfinite(res.h_root) else float("nan"),
    )
    return m, res
