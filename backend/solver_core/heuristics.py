r"""Heurística h_INEGI y cota inferior física de tiempo restante.

    h_INEGI(s) = h_serv(M) + h_conn(v, M) + h_giros(d_in, M)       s = (v, d_in, M)

Notación. M es la máscara de frentes YA censados; R_pend(M) = R \ M. Sea
omega(e) = w_d*d(e) + w_r*rho(e) el costo lineal del arco y D_und la métrica de
caminos mínimos de G_und con pesos omega (Floyd-Warshall).

1. h_serv(M) = sum_{e in R_pend(M)} [ omega(e) + w_s * t_serv(e) ]
   Todo frente pendiente se recorre al menos una vez y se censa exactamente una vez.

2. h_conn(v, M) = MST(T(M)) + min_{X in T(M)} dist(v, X)
   T(M) = {componentes débilmente conexos C_1..C_m de R_pend(M)} ∪ {depósito}
   (el depósito sólo si se exige regresar). dist(X, Y) = min D_und entre vértices
   de X y de Y. Los tramos de "traslado" (arcos que no censan) de cualquier ruta
   completa forman: (a) un primer tramo de v al primer terminal tocado y (b) una
   cadena que conecta todos los terminales, cuyo costo es >= MST(T(M)). Unir v al
   terminal más cercano (en lugar de incluir v como nodo del MST) mantiene la
   CONSISTENCIA: al moverse v->u sin censar, min_X dist(v,X) <= D_und(v,u) +
   min_X dist(u,X) (desigualdad del triángulo) y el MST no cambia; al censar e,
   el MST no disminuye (los componentes se dividen/encogen) salvo cuando el
   componente desaparece, caso cubierto por la unión de u al terminal más cercano.

3. h_giros(d_in, M) = w_g * [ 25*U + phi_min * max(0, n_dir - U) ]
   n_dir = |Theta(R_pend(M)) \ {d_in}| (o |Theta(R_pend)| - 1 si d_in = BOT): cada
   cambio de rumbo introduce a lo sumo un rumbo nuevo.
   U = #{w fondo de privada : existe frente pendiente w->x} (excepto w = v con
   d_in = BOT): salir de un fondo de privada tras haber llegado es SIEMPRE un
   retorno de 180° (phi = 25), y cada uno es un paso distinto.
   Por pasos: un giro de 90° reduce n_dir en <= 1 (H baja <= 10); un retorno
   reduce U y n_dir en <= 1 cada uno (H baja <= 25); seguir recto no cambia H.

La suma es consistente: h(s) - h(s') <= c(s, a, s') para toda transición
(verificado además empíricamente en ``tests/``).

Cota de tiempo (independiente de los pesos), análoga con D_fis:
    tau_lb_rest(s) = sum_{e in R_pend}[d(e)/v_cam + t_serv(e)]
                     + (MST_fis(T(M)) + min_X dist_fis(v, X)) / v_cam
                     + t_cruce_180*U + t_cruce_90*max(0, n_dir - U)

``mask_cache[M]`` memoiza todo lo que sólo depende de M: h_serv, componentes
(union-find), MST(T(M)) y MST_fis(T(M)) por Prim, rumbos pendientes y fondos de
privada pendientes. Lo que depende de v se calcula en O(|R_pend|).
"""
from __future__ import annotations

import math
from typing import NamedTuple

from .graph import DirectedMultigraph, UndirectedAux
from .model import BOT, PHI_MIN, PHI_RETORNO_180, Weights

INF = math.inf


class MaskInfo(NamedTuple):
    h_serv: float
    mst_und: float
    mst_fis: float
    tau_serv: float  # sum d/v_cam + t_serv de frentes pendientes
    dir_bits: int  # rumbos presentes en R_pend
    wout: frozenset  # fondos de privada con frente pendiente saliente
    pending: tuple  # índices (bit) de frentes pendientes
    components: tuple  # tuplas de índices de frentes por componente


class HBreakdown(NamedTuple):
    h: float
    h_serv: float
    h_conn: float
    h_giros: float
    tau_lb_rest: float


def _prim(m: int, weight) -> float:
    """MST por Prim en grafo completo de m nodos; weight(i, j) -> float."""
    if m <= 1:
        return 0.0
    in_tree = [False] * m
    best = [INF] * m
    best[0] = 0.0
    total = 0.0
    for _ in range(m):
        u = -1
        bu = INF
        for i in range(m):
            if not in_tree[i] and (u == -1 or best[i] < bu):
                u, bu = i, best[i]
        if bu == INF:
            return INF  # terminales desconectados
        in_tree[u] = True
        total += bu
        for j in range(m):
            if not in_tree[j]:
                w = weight(u, j)
                if w < best[j]:
                    best[j] = w
    return total


class HeuristicINEGI:
    def __init__(self, g: DirectedMultigraph, w: Weights, aux: UndirectedAux) -> None:
        self.g = g
        self.w = w
        self.aux = aux
        self.k = g.k
        self.depot = g.depot
        self.ret = g.return_to_depot
        self.v_cam = g.v_cam
        self.t90 = g.crossing.giro90
        self.t180 = g.crossing.retorno180
        self.mask_cache: dict[int, MaskInfo] = {}
        self.hits = 0
        self.misses = 0

        Du, Df = aux.D_und, aux.D_fis
        req = [g.arcs[i] for i in g.required]
        self.tail = [a.u for a in req]
        self.head = [a.v for a in req]
        self.hserv_i = [w.w_d * a.d + w.w_r * a.rho + w.w_s * a.t_serv for a in req]
        self.tserv_i = [a.d / g.v_cam + a.t_serv for a in req]
        self.theta_i = [a.theta for a in req]
        self.deadend_tail = [a.u if a.u in g.dead_ends else -1 for a in req]

        def arc_pair(D, i, j):
            ai, bi, aj, bj = self.tail[i], self.head[i], self.tail[j], self.head[j]
            return min(D[ai][aj], D[ai][bj], D[bi][aj], D[bi][bj])

        k = self.k
        self.ad_und = [[arc_pair(Du, i, j) for j in range(k)] for i in range(k)]
        self.ad_fis = [[arc_pair(Df, i, j) for j in range(k)] for i in range(k)]
        dep = g.depot
        self.adep_und = [min(Du[self.tail[i]][dep], Du[self.head[i]][dep]) for i in range(k)]
        self.adep_fis = [min(Df[self.tail[i]][dep], Df[self.head[i]][dep]) for i in range(k)]
        n = g.n
        self.vd_und = [[min(Du[v][self.tail[i]], Du[v][self.head[i]]) for i in range(k)] for v in range(n)]
        self.vd_fis = [[min(Df[v][self.tail[i]], Df[v][self.head[i]]) for i in range(k)] for v in range(n)]
        self.vdep_und = [Du[v][dep] for v in range(n)]
        self.vdep_fis = [Df[v][dep] for v in range(n)]

    # ------------------------------------------------------------ mask cache
    def mask_info(self, M: int) -> MaskInfo:
        info = self.mask_cache.get(M)
        if info is not None:
            self.hits += 1
            return info
        self.misses += 1
        info = self._compute_mask(M)
        self.mask_cache[M] = info
        return info

    @property
    def cache_hit_rate(self) -> float:
        tot = self.hits + self.misses
        return self.hits / tot if tot else 0.0

    def _compute_mask(self, M: int) -> MaskInfo:
        k = self.k
        pending = tuple(i for i in range(k) if not (M >> i) & 1)
        h_serv = 0.0
        tau_serv = 0.0
        dir_bits = 0
        wout = set()
        parent: dict[int, int] = {}

        def find(x: int) -> int:
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for i in pending:
            h_serv += self.hserv_i[i]
            tau_serv += self.tserv_i[i]
            dir_bits |= 1 << self.theta_i[i]
            if self.deadend_tail[i] >= 0:
                wout.add(self.deadend_tail[i])
            ra, rb = find(self.tail[i]), find(self.head[i])
            if ra != rb:
                parent[ra] = rb
        groups: dict[int, list[int]] = {}
        for i in pending:
            groups.setdefault(find(self.tail[i]), []).append(i)
        comps = tuple(tuple(c) for c in groups.values())
        mst_und = self._mst(comps, self.ad_und, self.adep_und)
        mst_fis = self._mst(comps, self.ad_fis, self.adep_fis)
        return MaskInfo(h_serv, mst_und, mst_fis, tau_serv, dir_bits, frozenset(wout), pending, comps)

    def _mst(self, comps, ad, adep) -> float:
        m = len(comps)
        ret = self.ret

        def weight(a: int, b: int) -> float:
            if a > b:
                a, b = b, a
            if ret and b == m:  # nodo depósito
                return min(adep[i] for i in comps[a])
            best = INF
            for i in comps[a]:
                row = ad[i]
                for j in comps[b]:
                    if row[j] < best:
                        best = row[j]
            return best

        return _prim(m + 1 if ret else m, weight)

    # --------------------------------------------------------- evaluation
    def _attach(self, v: int, info: MaskInfo, vd, vdep) -> float:
        pend = info.pending
        if pend:
            row = vd[v]
            best = INF
            for i in pend:
                d = row[i]
                if d < best:
                    best = d
            if self.ret:
                d = vdep[v]
                if d < best:
                    best = d
            return best
        return vdep[v] if self.ret else 0.0

    def _turn_counts(self, v: int, d_in: int, info: MaskInfo) -> tuple[int, int]:
        bits = info.dir_bits
        if d_in == BOT:
            n_dir = max(0, bits.bit_count() - 1)
            U = len(info.wout) - (1 if v in info.wout else 0)
        else:
            n_dir = (bits & ~(1 << d_in)).bit_count()
            U = len(info.wout)
        return n_dir, U

    def evaluate(self, v: int, d_in: int, M: int) -> tuple[float, float]:
        """Devuelve (h_INEGI(s), tau_lb_rest(s)). Ruta caliente del solver."""
        info = self.mask_info(M)
        n_dir, U = self._turn_counts(v, d_in, info)
        extra = n_dir - U if n_dir > U else 0
        h = (
            info.h_serv
            + info.mst_und
            + self._attach(v, info, self.vd_und, self.vdep_und)
            + self.w.w_g * (PHI_RETORNO_180 * U + PHI_MIN * extra)
        )
        tau_lb = (
            info.tau_serv
            + (info.mst_fis + self._attach(v, info, self.vd_fis, self.vdep_fis)) / self.v_cam
            + self.t180 * U
            + self.t90 * extra
        )
        return h, tau_lb

    def breakdown(self, v: int, d_in: int, M: int) -> HBreakdown:
        info = self.mask_info(M)
        n_dir, U = self._turn_counts(v, d_in, info)
        extra = max(0, n_dir - U)
        h_conn = info.mst_und + self._attach(v, info, self.vd_und, self.vdep_und)
        h_g = self.w.w_g * (PHI_RETORNO_180 * U + PHI_MIN * extra)
        h, tau_lb = self.evaluate(v, d_in, M)
        return HBreakdown(h, info.h_serv, h_conn, h_g, tau_lb)

    # Componentes individuales (API explícita) ---------------------------
    def h_serv(self, M: int) -> float:
        return self.mask_info(M).h_serv

    def h_conn(self, v: int, M: int) -> float:
        info = self.mask_info(M)
        return info.mst_und + self._attach(v, info, self.vd_und, self.vdep_und)

    def h_giros(self, d_in: int, M: int, v: int | None = None) -> float:
        info = self.mask_info(M)
        n_dir, U = self._turn_counts(self.depot if v is None else v, d_in, info)
        return self.w.w_g * (PHI_RETORNO_180 * U + PHI_MIN * max(0, n_dir - U))

    def tau_lb_rest(self, v: int, d_in: int, M: int) -> float:
        return self.evaluate(v, d_in, M)[1]
