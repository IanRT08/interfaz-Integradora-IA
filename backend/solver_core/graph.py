"""Multigrafo dirigido G = (V, E, R) y grafo auxiliar no dirigido G_und.

* ``DirectedMultigraph``: listas de adyacencia (sólo arcos transitables) sobre un
  multigrafo dirigido; se admiten arcos paralelos u->v (p. ej. arroyo vehicular y
  lateral de una avenida). Cada arco e tiene d(e), theta(e) ∈ {N,S,E,O}, rho(e),
  t_serv(e), ``transitable`` y ``mask_bit`` (1 << idx para frentes requeridos, 0 en
  otro caso).
* ``UndirectedAux``: G_und, versión no dirigida de los arcos transitables con
  peso lineal omega(e) = w_d*d(e) + w_r*rho(e) y peso físico d(e). Floyd-Warshall
  O(|V|^3) produce D_und (costo lineal ponderado) y D_fis (distancia física pura).

Este módulo no depende de la capa ``io_scenarios``: recibe un ``Mapping`` con el
esquema documentado en ``io_scenarios/loader.py``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

from .model import DIR_INDEX, CrossingTimes, Weights, opposite

INF = math.inf


@dataclass(slots=True)
class Arc:
    idx: int  # índice interno (posición en DirectedMultigraph.arcs)
    id: Any  # identificador externo (JSON)
    u: int  # índice interno de vértice origen
    v: int  # índice interno de vértice destino
    d: float
    theta: int
    rho: float
    t_serv: float
    transitable: bool
    required: bool = False
    req_idx: int = -1
    mask_bit: int = 0
    kind: str = "calle"
    label: str | None = None


@dataclass(slots=True)
class Vertex:
    idx: int
    id: Any
    x: float
    y: float
    kind: str = "interseccion"


@dataclass
class DirectedMultigraph:
    vertices: list[Vertex]
    arcs: list[Arc]
    depot: int
    return_to_depot: bool
    v_cam: float
    crossing: CrossingTimes
    T_max: float
    name: str = "scenario"
    out_arcs: list[list[int]] = field(default_factory=list)
    in_arcs: list[list[int]] = field(default_factory=list)
    required: list[int] = field(default_factory=list)  # índices de arco, orden = bit
    dead_ends: frozenset[int] = frozenset()

    # ------------------------------------------------------------------ build
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DirectedMultigraph":
        params = data["params"]
        vid_to_idx: dict[Any, int] = {}
        vertices: list[Vertex] = []
        for raw in data["vertices"]:
            if raw["id"] in vid_to_idx:
                raise ValueError(f"Vértice duplicado: {raw['id']}")
            idx = len(vertices)
            vid_to_idx[raw["id"]] = idx
            vertices.append(Vertex(idx, raw["id"], float(raw["x"]), float(raw["y"]), raw.get("kind", "interseccion")))

        aid_to_idx: dict[Any, int] = {}
        arcs: list[Arc] = []
        for raw in data["arcs"]:
            if raw["id"] in aid_to_idx:
                raise ValueError(f"Arco duplicado: {raw['id']}")
            theta = raw["theta"]
            if theta not in DIR_INDEX:
                raise ValueError(f"theta inválido en arco {raw['id']}: {theta!r}")
            d = float(raw["d"])
            rho = float(raw.get("rho", 0.0))
            ts = float(raw.get("t_serv", 0.0))
            if d <= 0 or rho < 0 or ts < 0:
                raise ValueError(f"Atributos inválidos en arco {raw['id']}")
            idx = len(arcs)
            aid_to_idx[raw["id"]] = idx
            arcs.append(
                Arc(
                    idx=idx,
                    id=raw["id"],
                    u=vid_to_idx[raw["u"]],
                    v=vid_to_idx[raw["v"]],
                    d=d,
                    theta=DIR_INDEX[theta],
                    rho=rho,
                    t_serv=ts,
                    transitable=bool(raw.get("transitable", True)),
                    kind=raw.get("kind", "calle"),
                    label=raw.get("label"),
                )
            )

        required: list[int] = []
        for rid in data["required"]:
            ai = aid_to_idx[rid]
            if arcs[ai].required:
                raise ValueError(f"Frente requerido duplicado: {rid}")
            arcs[ai].required = True
            arcs[ai].req_idx = len(required)
            arcs[ai].mask_bit = 1 << len(required)
            required.append(ai)

        tc = params.get("t_cruce", {})
        g = cls(
            vertices=vertices,
            arcs=arcs,
            depot=vid_to_idx[params["depot"]],
            return_to_depot=bool(params.get("return_to_depot", True)),
            v_cam=float(params["v_cam"]),
            crossing=CrossingTimes(
                recto=float(tc.get("recto", 0.10)),
                giro90=float(tc.get("giro90", 0.20)),
                retorno180=float(tc.get("retorno180", 0.35)),
            ),
            T_max=float(params["T_max"]),
            name=str(data.get("id", "scenario")),
            required=required,
        )
        if g.v_cam <= 0 or g.T_max <= 0:
            raise ValueError("v_cam y T_max deben ser positivos")
        g._build_adjacency()
        return g

    def _build_adjacency(self) -> None:
        n = len(self.vertices)
        self.out_arcs = [[] for _ in range(n)]
        self.in_arcs = [[] for _ in range(n)]
        for a in self.arcs:
            if a.transitable:
                self.out_arcs[a.u].append(a.idx)
                self.in_arcs[a.v].append(a.idx)
        self.dead_ends = frozenset(self._detect_dead_ends())

    def _detect_dead_ends(self) -> list[int]:
        """Vértices donde TODA salida tras una llegada es un retorno de 180°.

        w es fondo de privada/cerrada si tiene arcos de entrada transitables,
        todos con el mismo rumbo a, y todos sus arcos de salida tienen rumbo
        opuesto(a). Se usa en h_giros (retornos forzados).
        """
        res = []
        for w in range(len(self.vertices)):
            ins = self.in_arcs[w]
            outs = self.out_arcs[w]
            if not ins or not outs:
                continue
            a = self.arcs[ins[0]].theta
            if all(self.arcs[i].theta == a for i in ins) and all(
                self.arcs[o].theta == opposite(a) for o in outs
            ):
                res.append(w)
        return res

    # --------------------------------------------------------------- queries
    @property
    def n(self) -> int:
        return len(self.vertices)

    @property
    def k(self) -> int:
        return len(self.required)

    @property
    def full_mask(self) -> int:
        return (1 << len(self.required)) - 1

    def arc_by_id(self, arc_id: Any) -> Arc:
        for a in self.arcs:
            if a.id == arc_id:
                return a
        raise KeyError(arc_id)

    def undirected_aux(self, weights: Weights) -> "UndirectedAux":
        return UndirectedAux.build(self, weights)


@dataclass
class UndirectedAux:
    """G_und con matrices D_und (omega = w_d*d + w_r*rho) y D_fis (d)."""

    n: int
    D_und: list[list[float]]
    D_fis: list[list[float]]

    @classmethod
    def build(cls, g: DirectedMultigraph, w: Weights) -> "UndirectedAux":
        n = g.n
        D_und = [[INF] * n for _ in range(n)]
        D_fis = [[INF] * n for _ in range(n)]
        for i in range(n):
            D_und[i][i] = 0.0
            D_fis[i][i] = 0.0
        # Arista no dirigida {u, v}: mínimo sobre todos los arcos paralelos/antiparalelos.
        for a in g.arcs:
            if not a.transitable or a.u == a.v:
                continue
            lin = w.w_d * a.d + w.w_r * a.rho
            u, v = a.u, a.v
            if lin < D_und[u][v]:
                D_und[u][v] = D_und[v][u] = lin
            if a.d < D_fis[u][v]:
                D_fis[u][v] = D_fis[v][u] = a.d
        floyd_warshall(D_und)
        floyd_warshall(D_fis)
        return cls(n=n, D_und=D_und, D_fis=D_fis)


def floyd_warshall(D: list[list[float]]) -> None:
    """Floyd-Warshall in situ, O(|V|^3)."""
    n = len(D)
    for k in range(n):
        Dk = D[k]
        for i in range(n):
            dik = D[i][k]
            if dik == INF:
                continue
            Di = D[i]
            # Relajación vectorizada de la fila i a través de k.
            # (La fila k no cambia al relajarse por k porque D[k][k] = 0.)
            D[i] = [a if a <= dik + b else dik + b for a, b in zip(Di, Dk)]
