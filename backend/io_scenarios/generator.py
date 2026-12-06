"""Generador reproducible (semilla fija) de AGEB sintéticos tipo cuadrícula.

Capa ``io_scenarios``: SOLO construye diccionarios con el esquema JSON; no
importa nada de ``solver_core``. La calibración de T_max que requiere resolver
el problema vive en ``backend/build_scenarios.py`` (capa de orquestación).

Geometría:
  * Vértice (r, c) con id = r*cols + c, coordenadas (x_c, y_r) en metros,
    anchos de manzana aleatorios (semilla) para romper empates de distancia.
  * Cada calle genera dos arcos antiparalelos. Un arco u->v es el FRENTE de la
    manzana que queda a su derecha (recorrido en sentido horario de la manzana).
  * Privadas/cerradas: calle sin salida hacia fuera de la cuadrícula; sus dos
    frentes (ida y vuelta) son obligatorios y fuerzan un retorno de 180°.
  * Avenidas de riesgo vial alto con arcos paralelos "lateral" (multigrafo).
"""
from __future__ import annotations

import json
import random
from collections import deque
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
DEFAULT_PARAMS = {
    "v_cam": 75.0,  # m/min (4.5 km/h, caminata de entrevistador)
    "t_cruce": {"recto": 0.10, "giro90": 0.20, "retorno180": 0.35},  # min
    "return_to_depot": True,
}


class GridBuilder:
    def __init__(self, seed: int, cols: int, rows: int, block_range=(80, 130)) -> None:
        self.rng = random.Random(seed)
        self.seed = seed
        self.cols = cols
        self.rows = rows
        lo, hi = block_range
        widths = [self.rng.randint(lo, hi) for _ in range(cols - 1)]
        heights = [self.rng.randint(lo, hi) for _ in range(rows - 1)]
        self.xs = [0] + [sum(widths[: i + 1]) for i in range(cols - 1)]
        self.ys = [0] + [sum(heights[: i + 1]) for i in range(rows - 1)]
        self.vertices: list[dict] = []
        for r in range(rows):
            for c in range(cols):
                self.vertices.append({"id": self.vid(r, c), "x": float(self.xs[c]), "y": float(self.ys[r]), "kind": "interseccion"})
        self.arcs: list[dict] = []
        self.streets: dict[int, dict] = {}
        self.faces: dict[tuple[int, int, str], int] = {}  # (r, c, lado) -> arc id
        self._build_streets()

    # ---------------------------------------------------------------- basics
    def vid(self, r: int, c: int) -> int:
        return r * self.cols + c

    def _new_arc(self, u, v, theta, d, rho, t_serv, street, kind, label) -> int:
        aid = len(self.arcs)
        self.arcs.append(
            {
                "id": aid,
                "u": u,
                "v": v,
                "d": float(d),
                "theta": theta,
                "rho": round(rho, 1),
                "t_serv": round(t_serv, 1),
                "transitable": True,
                "kind": kind,
                "street": street,
                "label": label,
            }
        )
        self.streets.setdefault(street, {"id": street, "arcs": [], "kind": kind, "ends": (u, v)})["arcs"].append(aid)
        return aid

    def _serv(self) -> float:
        return self.rng.uniform(3.0, 8.0)

    def _build_streets(self) -> None:
        rows, cols = self.rows, self.cols
        sid = 0
        for r in range(rows):  # calles horizontales
            for c in range(cols - 1):
                a, b = self.vid(r, c), self.vid(r, c + 1)
                d = self.xs[c + 1] - self.xs[c]
                rho = self.rng.uniform(0.0, 8.0)
                south = (r - 1, c) if r >= 1 else None  # derecha de a->b (rumbo E)
                north = (r, c) if r <= rows - 2 else None  # derecha de b->a (rumbo O)
                e1 = self._new_arc(a, b, "E", d, rho, self._serv() if south else 0.0, sid, "calle",
                                   f"M{south[0]}-{south[1]}:N" if south else None)
                e2 = self._new_arc(b, a, "O", d, rho, self._serv() if north else 0.0, sid, "calle",
                                   f"M{north[0]}-{north[1]}:S" if north else None)
                if south:
                    self.faces[(south[0], south[1], "N")] = e1
                if north:
                    self.faces[(north[0], north[1], "S")] = e2
                sid += 1
        for r in range(rows - 1):  # calles verticales
            for c in range(cols):
                a, b = self.vid(r, c), self.vid(r + 1, c)
                d = self.ys[r + 1] - self.ys[r]
                rho = self.rng.uniform(0.0, 8.0)
                east = (r, c) if c <= cols - 2 else None  # derecha de a->b (rumbo N)
                west = (r, c - 1) if c >= 1 else None  # derecha de b->a (rumbo S)
                e1 = self._new_arc(a, b, "N", d, rho, self._serv() if east else 0.0, sid, "calle",
                                   f"M{east[0]}-{east[1]}:O" if east else None)
                e2 = self._new_arc(b, a, "S", d, rho, self._serv() if west else 0.0, sid, "calle",
                                   f"M{west[0]}-{west[1]}:E" if west else None)
                if east:
                    self.faces[(east[0], east[1], "O")] = e1
                if west:
                    self.faces[(west[0], west[1], "E")] = e2
                sid += 1
        self._next_street = sid

    # ---------------------------------------------------------- decorations
    def block_faces(self, r: int, c: int) -> list[int]:
        """Frentes de la manzana (r, c) en sentido horario: N, E, S, O."""
        return [self.faces[(r, c, s)] for s in ("N", "E", "S", "O")]

    def add_privadas(self, n: int) -> list[list[int]]:
        """Añade n privadas en bordes distintos; devuelve [[ida, vuelta], ...]."""
        rows, cols = self.rows, self.cols
        candidates = []
        for c in range(1, cols - 1):
            candidates.append((self.vid(rows - 1, c), "N", 0, 1))
            candidates.append((self.vid(0, c), "S", 0, -1))
        for r in range(1, rows - 1):
            candidates.append((self.vid(r, 0), "O", -1, 0))
            candidates.append((self.vid(r, cols - 1), "E", 1, 0))
        self.rng.shuffle(candidates)
        used_sides: list[str] = []
        res = []
        opp = {"N": "S", "S": "N", "E": "O", "O": "E"}
        for base, theta, dx, dy in candidates:
            if len(res) == n:
                break
            if theta in used_sides and len(used_sides) < 4:
                continue
            used_sides.append(theta)
            length = self.rng.randint(45, 70)
            bx, by = self.vertices[base]["x"], self.vertices[base]["y"]
            pid = len(self.vertices)
            self.vertices.append({"id": pid, "x": bx + dx * length, "y": by + dy * length, "kind": "fondo_privada"})
            sid = self._next_street
            self._next_street += 1
            rho = self.rng.uniform(0.0, 3.0)
            k = len(res) + 1
            ida = self._new_arc(base, pid, theta, length, rho, self._serv(), sid, "privada", f"P{k}:ida")
            vuelta = self._new_arc(pid, base, opp[theta], length, rho, self._serv(), sid, "privada", f"P{k}:vuelta")
            res.append([ida, vuelta])
        return res

    def add_avenues(self, row: int | None, col: int | None, lateral_prob: float = 0.5) -> list[int]:
        """Marca avenidas con riesgo vial alto y agrega arcos paralelos laterales."""
        av_streets = []
        for s in list(self.streets.values()):
            if s["kind"] != "calle":
                continue
            a, b = s["ends"]
            ra, ca = divmod(a, self.cols)
            rb, cb = divmod(b, self.cols)
            horiz = ra == rb
            if (row is not None and horiz and ra == row) or (col is not None and not horiz and ca == col):
                av_streets.append(s["id"])
        for sid in av_streets:
            s = self.streets[sid]
            s["kind"] = "avenida"
            rho = self.rng.uniform(70.0, 120.0)
            for aid in s["arcs"]:
                self.arcs[aid]["rho"] = round(rho, 1)
                self.arcs[aid]["kind"] = "avenida"
            if self.rng.random() < lateral_prob:
                for aid in list(s["arcs"]):
                    base = self.arcs[aid]
                    lid = len(self.arcs)
                    self.arcs.append(
                        {
                            **base,
                            "id": lid,
                            "d": float(round(base["d"] * 1.12, 1)),
                            "rho": round(self.rng.uniform(4.0, 10.0), 1),
                            "t_serv": 0.0,
                            "kind": "lateral",
                            "label": None,
                        }
                    )
                    s["arcs"].append(lid)
        return av_streets

    def _connected_without(self, blocked: set[int]) -> bool:
        adj: dict[int, list[int]] = {v["id"]: [] for v in self.vertices}
        for a in self.arcs:
            if a["street"] in blocked:
                continue
            adj[a["u"]].append(a["v"])
        start = self.vertices[0]["id"]
        seen = {start}
        dq = deque([start])
        while dq:
            x = dq.popleft()
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    dq.append(y)
        return len(seen) == len(self.vertices)

    def block_streets(self, n: int, protected_arcs: set[int], protected_vertices: set[int]) -> list[int]:
        """Bloquea n calles sin frentes requeridos, sin desconectar la red."""
        protected_streets = {self.arcs[a]["street"] for a in protected_arcs}
        cands = [
            s["id"]
            for s in self.streets.values()
            if s["kind"] == "calle"
            and s["id"] not in protected_streets
            and not (set(s["ends"]) & protected_vertices)
        ]
        self.rng.shuffle(cands)
        blocked: set[int] = set()
        for sid in cands:
            if len(blocked) == n:
                break
            if self._connected_without(blocked | {sid}):
                blocked.add(sid)
        for sid in blocked:
            for aid in self.streets[sid]["arcs"]:
                self.arcs[aid]["transitable"] = False
        return sorted(blocked)

    def force_block_street_of(self, arc_id: int) -> int:
        sid = self.arcs[arc_id]["street"]
        for aid in self.streets[sid]["arcs"]:
            self.arcs[aid]["transitable"] = False
        return sid

    def dispersed_blocks(self, n: int, min_sep: int = 2, exclude: set | None = None) -> list[tuple[int, int]]:
        cells = [(r, c) for r in range(self.rows - 1) for c in range(self.cols - 1) if not exclude or (r, c) not in exclude]
        self.rng.shuffle(cells)
        chosen: list[tuple[int, int]] = []
        for cell in cells:
            if all(abs(cell[0] - o[0]) + abs(cell[1] - o[1]) >= min_sep for o in chosen):
                chosen.append(cell)
            if len(chosen) == n:
                break
        if len(chosen) < n:
            raise ValueError("No hay suficientes manzanas dispersas")
        return chosen

    def to_dict(self, *, scenario_id, name, level, description, depot, required, t_max, blocked, extra_meta=None) -> dict:
        params = json.loads(json.dumps(DEFAULT_PARAMS))
        params["T_max"] = float(t_max)
        params["depot"] = depot
        meta = {
            "k": len(required),
            "n_vertices": len(self.vertices),
            "n_arcs": len(self.arcs),
            "n_privadas": sum(1 for v in self.vertices if v["kind"] == "fondo_privada"),
            "n_blocked_streets": len(blocked),
            "grid": [self.cols, self.rows],
        }
        meta.update(extra_meta or {})
        return {
            "schema_version": SCHEMA_VERSION,
            "id": scenario_id,
            "name": name,
            "level": level,
            "description": description,
            "seed": self.seed,
            "params": params,
            "vertices": self.vertices,
            "arcs": self.arcs,
            "required": list(required),
            "blocked_streets": list(blocked),
            "meta": meta,
        }


def crude_time_lb(scn: dict) -> float:
    """Cota inferior trivial de tiempo: sum_{e in R} d(e)/v_cam + t_serv(e)."""
    arcs = {a["id"]: a for a in scn["arcs"]}
    v = scn["params"]["v_cam"]
    return sum(arcs[r]["d"] / v + arcs[r]["t_serv"] for r in scn["required"])


# --------------------------------------------------------------- escenarios
SEEDS = {
    "nivel1_ageb_regular": 20260101,
    "nivel2_ageb_upm": 20260222,
    "nivel3_ageb_denso": 20260308,
    "control_infactible": 20260404,
    "escalamiento": 20260505,
}


def build_nivel1(t_max: float | None = None) -> dict:
    gb = GridBuilder(SEEDS["nivel1_ageb_regular"], cols=4, rows=4)
    (b1,) = gb.dispersed_blocks(1, exclude={(0, 2), (1, 2), (2, 2)})
    req = gb.block_faces(*b1)  # 4 frentes en sentido horario
    nb = (b1[0], b1[1] + 1)
    req.append(gb.faces[(nb[0], nb[1], "N")])  # 5º frente: manzana vecina
    depot = gb.vid(0, 0)
    scn = gb.to_dict(
        scenario_id="nivel1_ageb_regular",
        name="Nivel 1 - AGEB regular",
        level=1,
        description="Cuadrícula regular 4x4 (16 vértices), k=5 frentes en sentido horario, sin bloqueos, T_max holgado.",
        depot=depot,
        required=req,
        t_max=t_max or 1.0,
        blocked=[],
    )
    if t_max is None:
        scn["params"]["T_max"] = round(3.0 * crude_time_lb(scn) + 60.0, 1)
    return scn


def build_nivel2(t_max: float | None = None) -> dict:
    gb = GridBuilder(SEEDS["nivel2_ageb_upm"], cols=6, rows=5)
    priv = gb.add_privadas(2)
    blocks = gb.dispersed_blocks(2, min_sep=3)
    req: list[int] = [a for p in priv for a in p]
    for b in blocks:
        faces = gb.block_faces(*b)
        skip = gb.rng.randrange(4)
        req.extend(f for i, f in enumerate(faces) if i != skip)  # 3 frentes por UPM
    depot = gb.vid(0, 0)
    blocked = gb.block_streets(2, set(req), {depot})
    scn = gb.to_dict(
        scenario_id="nivel2_ageb_upm",
        name="Nivel 2 - AGEB con UPM dispersas",
        level=2,
        description="Red 6x5 + 2 privadas (32 vértices), k=10 frentes en UPM dispersas y privadas con retorno 180°, 2 calles bloqueadas, T_max ajustado.",
        depot=depot,
        required=req,
        t_max=t_max or 1.0,
        blocked=blocked,
        extra_meta={"upm_blocks": [list(b) for b in blocks]},
    )
    if t_max is None:
        scn["params"]["T_max"] = round(2.0 * crude_time_lb(scn) + 30.0, 1)
    return scn


def _nivel3_network(seed: int) -> GridBuilder:
    gb = GridBuilder(seed, cols=8, rows=7)
    gb.add_avenues(row=3, col=4, lateral_prob=0.5)
    return gb


def build_nivel3(t_max: float | None = None) -> dict:
    gb = _nivel3_network(SEEDS["nivel3_ageb_denso"])
    priv = gb.add_privadas(3)
    blocks = gb.dispersed_blocks(3, min_sep=3)
    req: list[int] = [a for p in priv for a in p]
    for b in blocks:
        faces = gb.block_faces(*b)
        skip = gb.rng.randrange(4)
        req.extend(f for i, f in enumerate(faces) if i != skip)
    depot = gb.vid(0, 0)
    blocked = gb.block_streets(4, set(req), {depot})
    scn = gb.to_dict(
        scenario_id="nivel3_ageb_denso",
        name="Nivel 3 - AGEB denso",
        level=3,
        description="Red 8x7 + 3 privadas (59 vértices), k=15 frentes, 4 bloqueos, avenidas con riesgo vial alto y laterales paralelos (multigrafo), T_max estricto.",
        depot=depot,
        required=req,
        t_max=t_max or 1.0,
        blocked=blocked,
        extra_meta={"upm_blocks": [list(b) for b in blocks], "avenidas": {"row": 3, "col": 4}},
    )
    if t_max is None:
        scn["params"]["T_max"] = round(1.6 * crude_time_lb(scn) + 20.0, 1)
    return scn


def build_control_infactible() -> dict:
    gb = GridBuilder(SEEDS["control_infactible"], cols=3, rows=4)
    req = gb.block_faces(0, 0) + [gb.faces[(1, 1, "N")], gb.faces[(1, 1, "E")]]
    blocked_frente = gb.faces[(1, 1, "E")]
    sid = gb.force_block_street_of(blocked_frente)
    depot = gb.vid(0, 0)
    scn = gb.to_dict(
        scenario_id="control_infactible",
        name="Control - instancia infactible",
        level=0,
        description="Cuadrícula 3x4 (12 vértices), k=6. Doble garantía de infactibilidad: un frente obligatorio está en una calle bloqueada y T_max es la mitad de la cota trivial sum(d/v_cam + t_serv).",
        depot=depot,
        required=req,
        t_max=1.0,
        blocked=[sid],
        extra_meta={"blocked_required_arc": blocked_frente},
    )
    scn["params"]["T_max"] = round(0.5 * crude_time_lb(scn), 1)
    return scn


def build_scaling(k: int, seed: int | None = None) -> dict:
    """Instancia de escalamiento: cuadrícula urbana 5x5 + 1 privada con k frentes anidados (k1 < k2 ⇒ R1 ⊂ R2)."""
    seed = SEEDS["escalamiento"] if seed is None else seed
    gb = GridBuilder(seed, cols=5, rows=5)
    gb.add_avenues(row=2, col=2, lateral_prob=0.5)
    priv = gb.add_privadas(1)
    # Barrido horario por manzanas contiguas (4 frentes por manzana UPM completa)
    cells = [
        (0, 0), (0, 1), (0, 2), (0, 3),
        (1, 3), (1, 2), (1, 1), (1, 0),
        (2, 0), (2, 1), (2, 2), (2, 3),
    ]
    order: list[int] = []
    for idx_c, cell in enumerate(cells):
        faces = gb.block_faces(*cell)
        order.extend(faces if idx_c % 2 == 0 else faces[:3])
    priv_flat = [a for p in priv for a in p]
    seq = order[:7] + priv_flat + order[7:]
    if k > len(seq):
        raise ValueError("k demasiado grande para la red de escalamiento")
    req = seq[:k]
    depot = gb.vid(0, 0)
    blocked = gb.block_streets(2, set(seq[:24]), {depot})
    scn = gb.to_dict(
        scenario_id=f"escalamiento_k{k:02d}",
        name=f"Escalamiento k={k}",
        level=9,
        description="Red urbana 5x5 + 1 privada con k frentes anidados para el estudio de escalamiento.",
        depot=depot,
        required=req,
        t_max=1.0,
        blocked=blocked,
    )
    scn["params"]["T_max"] = round(3.0 * crude_time_lb(scn) + 60.0, 1)
    return scn


def write_json(scn: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(scn, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


BUILDERS: dict[str, Any] = {
    "nivel1_ageb_regular": build_nivel1,
    "nivel2_ageb_upm": build_nivel2,
    "nivel3_ageb_denso": build_nivel3,
    "control_infactible": build_control_infactible,
}
