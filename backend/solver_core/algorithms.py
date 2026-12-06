"""Algoritmos de búsqueda de INEGI-ARPTP bajo una MISMA interfaz.

    fn(problem: SearchProblem, *, record_trace: bool = False,
       timeout_s: float | None = None) -> SearchResult

1. ``ucs``              f(n) = g(n). Dominancia EXACTA sólo entre etiquetas con la
                        misma llave (v, d_in, M): (g1 <= g2 and tau1 <= tau2).
2. ``greedy``           f(n) = h_INEGI(n), desempate por g(n). Misma dominancia exacta.
3. ``astar_base``       f(n) = g(n) + h_serv(M). Misma dominancia exacta.
4. ``astar_inegi_dom``  f(n) = g(n) + h_INEGI(n) con cubetas hash OpenDom/ClosedDom
                        indexadas por (v, d_in) y regla de dominancia por
                        subconjuntos ``(M1 & M2) == M2 and g1 <= g2 and tau1 <= tau2``,
                        eliminación perezosa (``obsolete``) en el MinHeap y poda
                        temprana ``tau' + tau_lb_rest > T_max``.

Estado s = (v, d_in, M); M = máscara de frentes censados. Al recorrer por primera
vez un frente requerido pendiente se censa (I_censar = 1): censar en la primera
pasada nunca empeora costo ni tiempo, así que es sin pérdida de generalidad.
Meta: M == FULL y (v == depósito si se exige regreso). En los cuatro algoritmos
T_max es restricción dura (tau' > T_max se descarta y se cuenta en ``n_tim``).
"""
from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass, field
from typing import Callable

from .graph import DirectedMultigraph
from .heuristics import HeuristicINEGI
from .model import DIR_NAMES, PHI_TABLE, Weights, get_profile

INF = math.inf
EPS = 1e-9

STATUS_OK = "SOLUCION"
STATUS_NONE = "SIN_SOLUCION"
STATUS_TIMEOUT = "TIMEOUT"
MAX_MEM_NODES = 450_000


# --------------------------------------------------------------------- data
@dataclass(slots=True)
class TraceEvent:
    kind: str  # push_open | pop_expand | prune_dominance | prune_time | goal_found
    node_id: int
    parent_id: int
    v: int
    d_in: str
    arc: object  # id externo del arco que generó el nodo (None en la raíz)
    f: float
    g: float
    h: float
    tau: float
    M: int


class Node:
    __slots__ = ("v", "d", "M", "g", "tau", "h", "parent", "arc", "obsolete", "closed", "nid")

    def __init__(self, v, d, M, g, tau, h, parent, arc, nid):
        self.v = v
        self.d = d
        self.M = M
        self.g = g
        self.tau = tau
        self.h = h
        self.parent = parent
        self.arc = arc
        self.obsolete = False
        self.closed = False
        self.nid = nid


@dataclass
class SearchResult:
    algorithm: str
    status: str
    cost: float | None
    path: list[int]  # índices internos de arco
    arc_ids: list[object]  # ids externos
    tau: float | None
    n_exp: int
    n_gen: int
    n_dom: int
    n_tim: int
    n_inf: int
    open_max: int
    cache_hits: int
    cache_misses: int
    h_root: float
    optimal: bool
    trace: list[TraceEvent] | None = None
    extra: dict = field(default_factory=dict)

    @property
    def depth(self) -> int:
        return len(self.path)

    @property
    def cache_hit_rate(self) -> float | None:
        tot = self.cache_hits + self.cache_misses
        return self.cache_hits / tot if tot else None

    @property
    def found(self) -> bool:
        return self.status == STATUS_OK


# ------------------------------------------------------------------ problem
class SearchProblem:
    """Preprocesamiento (G_und, Floyd-Warshall, tablas) para un perfil de pesos."""

    def __init__(self, graph: DirectedMultigraph, profile: str | Weights) -> None:
        self.graph = graph
        self.weights = w = get_profile(profile)
        self.aux = graph.undirected_aux(w)
        self.heuristic = HeuristicINEGI(graph, w, self.aux)
        v_cam = graph.v_cam
        # out[v] = [(arc_idx, head, theta, mask_bit, c_base, c_serv, t_base, t_serv)]
        self.out = [
            [
                (
                    a.idx,
                    a.v,
                    a.theta,
                    a.mask_bit,
                    w.w_d * a.d + w.w_r * a.rho,
                    w.w_s * a.t_serv,
                    a.d / v_cam,
                    a.t_serv,
                )
                for a in (graph.arcs[i] for i in graph.out_arcs[u])
            ]
            for u in range(graph.n)
        ]
        self.turn_cost = [[w.w_g * PHI_TABLE[di][th] for th in range(4)] for di in range(5)]
        self.turn_time = [list(r) for r in graph.crossing.table()]
        self.hserv_i = list(self.heuristic.hserv_i)

    def reset(self) -> None:
        """Vacía mask_cache para que cada corrida empiece en frío."""
        h = self.heuristic
        h.mask_cache.clear()
        h.hits = h.misses = 0

    def is_goal(self, v: int, M: int) -> bool:
        g = self.graph
        return M == g.full_mask and (not g.return_to_depot or v == g.depot)


def _reconstruct(node: Node) -> list[int]:
    path = []
    while node.parent is not None:
        path.append(node.arc)
        node = node.parent
    path.reverse()
    return path


def _ev(kind, node, f, arcs):
    return TraceEvent(
        kind=kind,
        node_id=node.nid,
        parent_id=node.parent.nid if node.parent is not None else -1,
        v=node.v,
        d_in=DIR_NAMES[node.d],
        arc=arcs[node.arc].id if node.arc is not None else None,
        f=f,
        g=node.g,
        h=node.h,
        tau=node.tau,
        M=node.M,
    )


def _result(problem, name, status, node, counters, trace, h_root, optimal):
    arcs = problem.graph.arcs
    path = _reconstruct(node) if node is not None else []
    return SearchResult(
        algorithm=name,
        status=status,
        cost=node.g if node is not None else None,
        path=path,
        arc_ids=[arcs[i].id for i in path],
        tau=node.tau if node is not None else None,
        n_exp=counters[0],
        n_gen=counters[1],
        n_dom=counters[2],
        n_tim=counters[3],
        n_inf=counters[4],
        open_max=counters[5],
        cache_hits=problem.heuristic.hits,
        cache_misses=problem.heuristic.misses,
        h_root=h_root,
        optimal=optimal and status == STATUS_OK,
        trace=trace,
    )


# ------------------------------------------- UCS / Greedy / A* base (Pareto)
def _pareto_search(problem: SearchProblem, mode: str, record_trace: bool, timeout_s: float | None) -> SearchResult:
    problem.reset()
    G = problem.graph
    arcs = G.arcs
    out = problem.out
    turn_cost = problem.turn_cost
    turn_time = problem.turn_time
    T_max = G.T_max
    n_v = G.n
    H = problem.heuristic
    hserv_i = problem.hserv_i
    is_goal = problem.is_goal
    trace: list[TraceEvent] | None = [] if record_trace else None
    deadline = time.perf_counter_ns() + int(timeout_s * 1e9) if timeout_s else None

    n_exp = n_gen = n_dom = n_tim = n_inf = 0
    open_count = open_max = 0
    seq = 0

    if mode == "ucs":
        h0 = 0.0
    elif mode == "astar_base":
        h0 = sum(hserv_i)
    else:  # greedy
        h0 = H.evaluate(G.depot, 4, 0)[0]
    root = Node(G.depot, 4, 0, 0.0, 0.0, h0, None, None, 0)
    nid = 1

    def prio(g, h):
        if mode == "ucs":
            return (g,)
        if mode == "astar_base":
            return (g + h, h)
        return (h, g)

    def fval(node):
        return node.g if mode == "ucs" else (node.g + node.h if mode == "astar_base" else node.h)

    labels: dict[int, list[Node]] = {(0 * n_v + root.v) * 5 + root.d: [root]}
    heap = [(*prio(0.0, h0), seq, root)]
    open_count = open_max = 1
    if trace is not None:
        trace.append(_ev("push_open", root, fval(root), arcs))
    name = mode
    optimal = mode != "greedy"

    while heap:
        node = heapq.heappop(heap)[-1]
        if node.obsolete:
            continue
        open_count -= 1
        node.closed = True
        v, d, M, g, tau = node.v, node.d, node.M, node.g, node.tau
        if trace is not None:
            trace.append(_ev("pop_expand", node, fval(node), arcs))
        if is_goal(v, M):
            if trace is not None:
                trace.append(_ev("goal_found", node, fval(node), arcs))
            return _result(problem, name, STATUS_OK, node, (n_exp, n_gen, n_dom, n_tim, n_inf, open_max), trace, h0, optimal)
        n_exp += 1
        if deadline is not None and not (n_exp & 63) and time.perf_counter_ns() > deadline:
            return _result(problem, name, STATUS_TIMEOUT, None, (n_exp, n_gen, n_dom, n_tim, n_inf, open_max), trace, h0, optimal)
        tc_row = turn_cost[d]
        tt_row = turn_time[d]
        for ai, u, th, bit, cb, cs, tb, ts in out[v]:
            if bit and not (M & bit):
                M2 = M | bit
                c = cb + cs + tc_row[th]
                tau2 = tau + tb + ts + tt_row[th]
                served = True
            else:
                M2 = M
                c = cb + tc_row[th]
                tau2 = tau + tb + tt_row[th]
                served = False
            g2 = g + c
            n_gen += 1
            if tau2 > T_max + EPS:
                n_tim += 1
                if trace is not None:
                    h2_t = 0.0 if mode == "ucs" else (node.h - hserv_i[arcs[ai].req_idx] if (mode == "astar_base" and served) else (node.h if mode == "astar_base" else H.evaluate(u, th, M2)[0]))
                    trace.append(_ev("prune_time", Node(u, th, M2, g2, tau2, h2_t, node, ai, nid), g2 if mode == "ucs" else (g2 + h2_t if mode == "astar_base" else h2_t), arcs))
                    nid += 1
                continue
            key = (M2 * n_v + u) * 5 + th
            labs = labels.get(key)
            if labs is not None:
                dominated = False
                for lab in labs:
                    if lab.g <= g2 + EPS and lab.tau <= tau2 + EPS:
                        dominated = True
                        break
                if dominated:
                    n_dom += 1
                    if trace is not None:
                        h2_t = 0.0 if mode == "ucs" else (node.h - hserv_i[arcs[ai].req_idx] if (mode == "astar_base" and served) else (node.h if mode == "astar_base" else H.evaluate(u, th, M2)[0]))
                        trace.append(_ev("prune_dominance", Node(u, th, M2, g2, tau2, h2_t, node, ai, nid), g2 if mode == "ucs" else (g2 + h2_t if mode == "astar_base" else h2_t), arcs))
                        nid += 1
                    continue
            if mode == "ucs":
                h2 = 0.0
            elif mode == "astar_base":
                h2 = node.h - hserv_i[arcs[ai].req_idx] if served else node.h
            else:
                h2 = H.evaluate(u, th, M2)[0]
            if h2 == INF:
                n_inf += 1
                continue
            child = Node(u, th, M2, g2, tau2, h2, node, ai, nid)
            nid += 1
            if labs is not None:
                keep = []
                for lab in labs:
                    if g2 <= lab.g + EPS and tau2 <= lab.tau + EPS:
                        if not lab.closed and not lab.obsolete:
                            lab.obsolete = True
                            open_count -= 1
                            n_dom += 1
                            if trace is not None:
                                trace.append(_ev("prune_dominance", lab, fval(lab), arcs))
                    else:
                        keep.append(lab)
                keep.append(child)
                labels[key] = keep
            else:
                labels[key] = [child]
            seq += 1
            heapq.heappush(heap, (*prio(g2, h2), seq, child))
            open_count += 1
            if open_count > open_max:
                open_max = open_count
            if trace is not None:
                trace.append(_ev("push_open", child, fval(child), arcs))

    return _result(problem, name, STATUS_NONE, None, (n_exp, n_gen, n_dom, n_tim, n_inf, open_max), trace, h0, optimal)


def ucs(problem: SearchProblem, *, record_trace: bool = False, timeout_s: float | None = None) -> SearchResult:
    return _pareto_search(problem, "ucs", record_trace, timeout_s)


def greedy(problem: SearchProblem, *, record_trace: bool = False, timeout_s: float | None = None) -> SearchResult:
    return _pareto_search(problem, "greedy", record_trace, timeout_s)


def astar_base(problem: SearchProblem, *, record_trace: bool = False, timeout_s: float | None = None) -> SearchResult:
    return _pareto_search(problem, "astar_base", record_trace, timeout_s)


# ------------------------------------------------------- A* INEGI + Dom
def astar_inegi_dom(problem: SearchProblem, *, record_trace: bool = False, timeout_s: float | None = None) -> SearchResult:
    problem.reset()
    G = problem.graph
    arcs = G.arcs
    out = problem.out
    turn_cost = problem.turn_cost
    turn_time = problem.turn_time
    T_max = G.T_max
    evaluate = problem.heuristic.evaluate
    is_goal = problem.is_goal
    trace: list[TraceEvent] | None = [] if record_trace else None
    deadline = time.perf_counter_ns() + int(timeout_s * 1e9) if timeout_s else None
    name = "astar_inegi_dom"

    n_exp = n_gen = n_dom = n_tim = n_inf = 0
    seq = 0
    h0, lb0 = evaluate(G.depot, 4, 0)
    root = Node(G.depot, 4, 0, 0.0, 0.0, h0, None, None, 0)
    nid = 1
    if h0 == INF or lb0 > T_max + EPS:
        n_tim += 1 if lb0 > T_max + EPS else 0
        n_inf += 1 if h0 == INF else 0
        if trace is not None:
            trace.append(_ev("prune_time", root, h0, arcs))
        return _result(problem, name, STATUS_NONE, None, (0, 0, 0, n_tim, n_inf, 0), trace, h0, True)

    open_dom: dict[int, dict[int, Node]] = {root.v * 5 + root.d: {0: root}}
    closed_dom: dict[int, list[Node]] = {}
    heap = [(h0, h0, seq, root)]
    open_count = open_max = 1
    if trace is not None:
        trace.append(_ev("push_open", root, h0, arcs))

    while heap:
        f, _, _, node = heapq.heappop(heap)
        if node.obsolete:  # eliminación perezosa
            continue
        open_count -= 1
        v, d, M, g, tau = node.v, node.d, node.M, node.g, node.tau
        key = v * 5 + d
        del open_dom[key][node.nid]
        node.closed = True
        cl = closed_dom.get(key)
        if cl is None:
            closed_dom[key] = [node]
        else:
            cl.append(node)
        if trace is not None:
            trace.append(_ev("pop_expand", node, f, arcs))
        if is_goal(v, M):
            if trace is not None:
                trace.append(_ev("goal_found", node, f, arcs))
            return _result(problem, name, STATUS_OK, node, (n_exp, n_gen, n_dom, n_tim, n_inf, open_max), trace, h0, True)
        n_exp += 1
        if deadline is not None and not (n_exp & 63) and time.perf_counter_ns() > deadline:
            return _result(problem, name, STATUS_TIMEOUT, None, (n_exp, n_gen, n_dom, n_tim, n_inf, open_max), trace, h0, True)
        tc_row = turn_cost[d]
        tt_row = turn_time[d]
        for ai, u, th, bit, cb, cs, tb, ts in out[v]:
            if bit and not (M & bit):
                M2 = M | bit
                g2 = g + cb + cs + tc_row[th]
                tau2 = tau + tb + ts + tt_row[th]
            else:
                M2 = M
                g2 = g + cb + tc_row[th]
                tau2 = tau + tb + tt_row[th]
            n_gen += 1
            key2 = u * 5 + th
            # 1) Dominancia ANTES de evaluar heurística: ahorra Prim/MST cuando el estado ya está dominado.
            dominated = False
            cl = closed_dom.get(key2)
            if cl is not None:
                for o in cl:
                    if (o.M & M2) == M2 and o.g <= g2 + EPS and o.tau <= tau2 + EPS:
                        dominated = True
                        break
            op = open_dom.get(key2)
            if not dominated and op:
                for o in op.values():
                    if (o.M & M2) == M2 and o.g <= g2 + EPS and o.tau <= tau2 + EPS:
                        dominated = True
                        break
            if dominated:
                n_dom += 1
                if trace is not None:
                    h2_tr, _ = evaluate(u, th, M2)
                    trace.append(_ev("prune_dominance", Node(u, th, M2, g2, tau2, h2_tr, node, ai, nid), g2 + h2_tr, arcs))
                    nid += 1
                continue
            # 2) Evaluación de h_INEGI y cota inferior temporal sólo para estados no dominados.
            h2, lb2 = evaluate(u, th, M2)
            if h2 == INF:
                n_inf += 1
                continue
            if tau2 + lb2 > T_max + EPS:  # poda temprana por infactibilidad temporal
                n_tim += 1
                if trace is not None:
                    trace.append(_ev("prune_time", Node(u, th, M2, g2, tau2, h2, node, ai, nid), g2 + h2, arcs))
                    nid += 1
                continue
            child = Node(u, th, M2, g2, tau2, h2, node, ai, nid)
            nid += 1
            # El nuevo estado invalida (perezosamente) a los que domina.
            if op:
                victims = [
                    o for o in op.values() if (M2 & o.M) == o.M and g2 <= o.g + EPS and tau2 <= o.tau + EPS
                ]
                for o in victims:
                    o.obsolete = True
                    del op[o.nid]
                    open_count -= 1
                    n_dom += 1
                    if trace is not None:
                        trace.append(_ev("prune_dominance", o, o.g + o.h, arcs))
            else:
                op = open_dom[key2] = {}
            if cl:
                closed_dom[key2] = [
                    o for o in cl if not ((M2 & o.M) == o.M and g2 <= o.g + EPS and tau2 <= o.tau + EPS)
                ]
            op[child.nid] = child
            f2 = g2 + h2
            seq += 1
            heapq.heappush(heap, (f2, h2, seq, child))
            open_count += 1
            if open_count > open_max:
                open_max = open_count
            if trace is not None:
                trace.append(_ev("push_open", child, f2, arcs))

    return _result(problem, name, STATUS_NONE, None, (n_exp, n_gen, n_dom, n_tim, n_inf, open_max), trace, h0, True)


# ----------------------------------------------------------------- registry
ALGORITHMS: dict[str, Callable[..., SearchResult]] = {
    "ucs": ucs,
    "greedy": greedy,
    "astar_base": astar_base,
    "astar_inegi_dom": astar_inegi_dom,
}


def solve(problem: SearchProblem, algorithm: str, *, record_trace: bool = False, timeout_s: float | None = None) -> SearchResult:
    try:
        fn = ALGORITHMS[algorithm]
    except KeyError as exc:
        raise KeyError(f"Algoritmo desconocido '{algorithm}'. Opciones: {sorted(ALGORITHMS)}") from exc
    return fn(problem, record_trace=record_trace, timeout_s=timeout_s)
