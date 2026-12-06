"""Servidor HTTP mínimo FastAPI para INEGI-ARPTP.

Capa de transporte desacoplada entre ``io_scenarios`` / ``solver_core`` /
``metrics`` y la estación de trabajo ``ui_visualizer``:
  * GET  /api/scenarios           -> lista resumida de escenarios predefinidos + perfiles
  * GET  /api/scenarios/{name}    -> JSON completo validado del escenario
  * POST /api/validate            -> valida un JSON cargado por el usuario
  * POST /api/solve               -> ejecuta un algoritmo devolviendo SearchResult + métricas + trace_log
  * POST /api/compare             -> ejecuta los 4 algoritmos sobre la instancia activa (sin trace_log)
  * GET  /api/benchmarks          -> devuelve results_summary.md parseado y sirve fig3_escalamiento.png
"""
from __future__ import annotations

import copy
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from io_scenarios import SCENARIO_NAMES, ScenarioError, load_scenario, validate_scenario  # noqa: E402
from metrics import Stopwatch, effective_branching_factor, route_statistics  # noqa: E402
from solver_core import (  # noqa: E402
    ALGORITHMS,
    PROFILES,
    STATUS_NONE,
    STATUS_OK,
    STATUS_TIMEOUT,
    DirectedMultigraph,
    SearchProblem,
    Weights,
    solve,
)

MAX_TRACE_EVENTS = 25_000

app = FastAPI(
    title="INEGI-ARPTP Solver API",
    version="1.0.0",
    description="API técnica desacoplada para simulación heurística de barrido censal INEGI-ARPTP.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CustomWeights(BaseModel):
    w_d: float = Field(..., gt=0.0)
    w_s: float = Field(..., ge=0.0)
    w_g: float = Field(..., ge=0.0)
    w_r: float = Field(..., ge=0.0)
    name: str = "custom"


class SolveRequest(BaseModel):
    scenario_id: str | None = None
    scenario_data: dict[str, Any] | None = None
    algorithm: str = "astar_inegi_dom"
    profile: str = "menos_vueltas"
    weights: CustomWeights | None = None
    T_max: float | None = Field(default=None, gt=0.0)
    record_trace: bool = True
    timeout_s: float = Field(default=15.0, gt=0.1, le=60.0)


class CompareRequest(BaseModel):
    scenario_id: str | None = None
    scenario_data: dict[str, Any] | None = None
    profile: str = "menos_vueltas"
    weights: CustomWeights | None = None
    T_max: float | None = Field(default=None, gt=0.0)
    timeout_s: float = Field(default=8.0, gt=0.1, le=30.0)


def _resolve_scenario(scenario_id: str | None, scenario_data: dict[str, Any] | None, t_max: float | None) -> dict[str, Any]:
    if scenario_data is not None:
        try:
            scn = copy.deepcopy(validate_scenario(scenario_data))
        except ScenarioError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    elif scenario_id is not None:
        try:
            scn = copy.deepcopy(load_scenario(scenario_id))
        except (FileNotFoundError, ScenarioError) as exc:
            raise HTTPException(status_code=404, detail=f"Escenario no encontrado o inválido: {exc}") from exc
    else:
        raise HTTPException(status_code=400, detail="Se requiere scenario_id o scenario_data.")

    if t_max is not None:
        scn["params"]["T_max"] = float(t_max)
    return scn


def _resolve_weights(profile: str, custom: CustomWeights | None) -> Weights:
    if custom is not None:
        try:
            return Weights(
                w_d=custom.w_d,
                w_s=custom.w_s,
                w_g=custom.w_g,
                w_r=custom.w_r,
                name=custom.name or profile or "custom",
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if profile not in PROFILES:
        raise HTTPException(status_code=400, detail=f"Perfil desconocido: {profile}")
    return PROFILES[profile]


def _diagnose_infeasibility(scn: dict[str, Any], graph: DirectedMultigraph, problem: SearchProblem, res) -> str | None:
    if res.status == STATUS_OK:
        return None
    if res.status == STATUS_TIMEOUT:
        return f"Tiempo límite de búsqueda agotado ({res.n_exp:,} expansiones sin alcanzar estado meta)."

    # Verificar frentes obligatorios en calles bloqueadas (no transitables)
    blocked_req = [a.id for idx in graph.required for a in [graph.arcs[idx]] if not a.transitable]
    reasons: list[str] = []
    if blocked_req:
        reasons.append(f"Frente(s) obligatorio(s) en vialidad bloqueada: arco(s) {blocked_req}.")

    # Verificar desconexión topológica desde el depósito
    _, tau_lb0 = problem.heuristic.evaluate(graph.depot, 4, 0)
    if res.h_root == float("inf"):
        reasons.append("Subgrafo transitable desconectado respecto a frentes pendientes o depósito.")
    elif tau_lb0 > graph.T_max + 1e-9:
        reasons.append(
            f"Ventana operativa insuficiente desde el origen: cota física mínima τ_lb(s₀) = {tau_lb0:.2f} min > T_max = {graph.T_max:.2f} min."
        )
    elif res.n_tim > 0:
        reasons.append(
            f"Límite de jornada T_max = {graph.T_max:.2f} min excedido en todas las trayectorias candidatas ({res.n_tim:,} podas temporales)."
        )

    if not reasons:
        reasons.append("Espacio de estados agotado sin ruta factible que cubra los k frentes y retorne al depósito.")
    return " ".join(reasons)


def _derive_blocks(scn: dict[str, Any]) -> list[dict[str, Any]]:
    """Deriva polígonos de manzanas urbanas a partir de las etiquetas M{r}-{c}:{lado} o la malla."""
    vmap = {v["id"]: v for v in scn["vertices"]}
    xs = sorted({float(v["x"]) for v in scn["vertices"] if v.get("kind", "interseccion") == "interseccion"})
    ys = sorted({float(v["y"]) for v in scn["vertices"] if v.get("kind", "interseccion") == "interseccion"})
    if len(xs) < 2 or len(ys) < 2:
        return []

    upm_set = {tuple(b) for b in scn.get("meta", {}).get("upm_blocks", [])}
    req_set = set(scn["required"])
    req_blocks: set[tuple[int, int]] = set()
    for a in scn["arcs"]:
        lbl = a.get("label") or ""
        if a["id"] in req_set and lbl.startswith("M") and ":" in lbl:
            rc = lbl[1:].split(":")[0].split("-")
            if len(rc) == 2 and rc[0].isdigit() and rc[1].isdigit():
                req_blocks.add((int(rc[0]), int(rc[1])))

    blocks: list[dict[str, Any]] = []
    inset = 15.5  # margen visual de calzada (metros) para separar flechas, cotas y manzanas sin traslapes
    for r in range(len(ys) - 1):
        for c in range(len(xs) - 1):
            x0, x1 = xs[c], xs[c + 1]
            y0, y1 = ys[r], ys[r + 1]
            ix = min(inset, (x1 - x0) * 0.22)
            iy = min(inset, (y1 - y0) * 0.22)
            is_upm = (r, c) in upm_set or (r, c) in req_blocks
            blocks.append(
                {
                    "id": f"M{r}-{c}",
                    "row": r,
                    "col": c,
                    "x": x0 + ix,
                    "y": y0 + iy,
                    "width": (x1 - x0) - 2 * ix,
                    "height": (y1 - y0) - 2 * iy,
                    "is_upm": is_upm,
                }
            )
    return blocks


def _execute_single(scn: dict[str, Any], alg: str, weights: Weights, record_trace: bool, timeout_s: float) -> dict[str, Any]:
    if alg not in ALGORITHMS:
        raise HTTPException(status_code=400, detail=f"Algoritmo desconocido: {alg}")

    sw = Stopwatch()
    graph = DirectedMultigraph.from_dict(scn)
    problem = SearchProblem(graph, weights)
    t_pre_ms = sw.lap_ns() / 1e6

    sw_b = Stopwatch()
    res = solve(problem, alg, record_trace=record_trace, timeout_s=timeout_s)
    t_busq_ms = sw_b.lap_ns() / 1e6

    stats = route_statistics(graph, res.path, weights) if res.status == STATUS_OK else None
    b_star = effective_branching_factor(res.n_exp, res.depth) if res.status == STATUS_OK else None

    # Mapear pasos de la ruta óptima con I_censar exacto por paso
    route_steps: list[dict[str, Any]] = []
    if res.status == STATUS_OK:
        served_mask = 0
        for step_num, ai in enumerate(res.path, start=1):
            arc = graph.arcs[ai]
            censar = bool(arc.mask_bit) and not (served_mask & arc.mask_bit)
            if censar:
                served_mask |= arc.mask_bit
            route_steps.append(
                {
                    "step": step_num,
                    "arc_id": arc.id,
                    "u": graph.vertices[arc.u].id,
                    "v": graph.vertices[arc.v].id,
                    "censar": censar,
                    "label": arc.label,
                    "d": arc.d,
                }
            )

    trace_out: list[dict[str, Any]] = []
    trace_truncated = False
    if record_trace and res.trace is not None:
        raw_trace = res.trace
        if len(raw_trace) > MAX_TRACE_EVENTS:
            trace_truncated = True
            # Preservar inicio, muestreo uniforme y cola final (incluyendo goal_found)
            head = raw_trace[:2000]
            tail = raw_trace[-2000:]
            mid = raw_trace[2000:-2000]
            stride = max(1, len(mid) // (MAX_TRACE_EVENTS - 4000))
            sampled = head + mid[::stride][: MAX_TRACE_EVENTS - 4000] + tail
            raw_trace = sampled
        v_ids = [v.id for v in graph.vertices]
        trace_out = [
            {
                "kind": ev.kind,
                "node_id": ev.node_id,
                "parent_id": ev.parent_id,
                "v": v_ids[ev.v],
                "d_in": ev.d_in,
                "arc": ev.arc,
                "f": round(ev.f, 4) if ev.f != float("inf") else None,
                "g": round(ev.g, 4),
                "h": round(ev.h, 4) if ev.h != float("inf") else None,
                "tau": round(ev.tau, 4),
                "M": ev.M,
            }
            for ev in raw_trace
        ]

    reason = _diagnose_infeasibility(scn, graph, problem, res)

    return {
        "algorithm": alg,
        "profile": weights.name,
        "weights": asdict(weights),
        "status": res.status,
        "optimal": res.optimal,
        "reason": reason,
        "metrics": {
            "t_pre_ms": t_pre_ms,
            "t_busq_ms": t_busq_ms,
            "cost": res.cost,
            "depth": res.depth,
            "n_exp": res.n_exp,
            "n_gen": res.n_gen,
            "n_dom": res.n_dom,
            "n_tim": res.n_tim,
            "n_inf": res.n_inf,
            "open_max": res.open_max,
            "cache_hit_rate": res.cache_hit_rate,
            "b_star": b_star,
            "h_root": res.h_root if res.h_root != float("inf") else None,
            "distance_m": stats["distance_m"] if stats else None,
            "turns_90": stats["turns_90"] if stats else None,
            "returns_180": stats["returns_180"] if stats else None,
            "risk": stats["risk"] if stats else None,
            "tau_min": res.tau,
            "T_max": graph.T_max,
            "k_total": graph.k,
            "k_served": graph.k if res.status == STATUS_OK else 0,
        },
        "arc_ids": res.arc_ids,
        "route_steps": route_steps,
        "trace_log": trace_out,
        "trace_total_count": len(res.trace) if res.trace is not None else 0,
        "trace_truncated": trace_truncated,
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "inegi-arptp-api"}


@app.get("/api/scenarios")
def get_scenarios() -> dict[str, Any]:
    items = []
    for name in SCENARIO_NAMES:
        scn = load_scenario(name)
        items.append(
            {
                "id": scn["id"],
                "name": scn["name"],
                "level": scn.get("level", 0),
                "description": scn.get("description", ""),
                "T_max": scn["params"]["T_max"],
                "depot": scn["params"]["depot"],
                "k": len(scn["required"]),
                "n_vertices": len(scn["vertices"]),
                "n_arcs": len(scn["arcs"]),
                "meta": scn.get("meta", {}),
            }
        )
    profiles = {k: asdict(v) for k, v in PROFILES.items()}
    return {"scenarios": items, "profiles": profiles, "algorithms": list(ALGORITHMS.keys())}


@app.get("/api/scenarios/{scenario_id}")
def get_scenario_detail(scenario_id: str) -> dict[str, Any]:
    try:
        scn = load_scenario(scenario_id)
    except (FileNotFoundError, ScenarioError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {**scn, "blocks": _derive_blocks(scn)}


@app.post("/api/validate")
def validate_uploaded(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        scn = copy.deepcopy(validate_scenario(payload))
    except ScenarioError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**scn, "blocks": _derive_blocks(scn)}


@app.post("/api/solve")
def post_solve(req: SolveRequest) -> dict[str, Any]:
    scn = _resolve_scenario(req.scenario_id, req.scenario_data, req.T_max)
    weights = _resolve_weights(req.profile, req.weights)
    return _execute_single(scn, req.algorithm, weights, req.record_trace, req.timeout_s)


@app.post("/api/compare")
def post_compare(req: CompareRequest) -> dict[str, Any]:
    scn = _resolve_scenario(req.scenario_id, req.scenario_data, req.T_max)
    weights = _resolve_weights(req.profile, req.weights)
    rows = []
    for alg in ("ucs", "greedy", "astar_base", "astar_inegi_dom"):
        out = _execute_single(scn, alg, weights, record_trace=False, timeout_s=req.timeout_s)
        rows.append(
            {
                "algorithm": alg,
                "status": out["status"],
                "optimal": out["optimal"],
                "reason": out["reason"],
                "metrics": out["metrics"],
            }
        )
    return {"scenario_id": scn["id"], "profile": weights.name, "T_max": scn["params"]["T_max"], "results": rows}


def _parse_markdown_tables(md: str) -> dict[str, Any]:
    sections: list[dict[str, Any]] = []
    current_title = "Resumen"
    current_desc: list[str] = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("## "):
            current_title = line[3:].strip()
            current_desc = []
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|"):
            headers = [c.strip() for c in line.strip("|").split("|")]
            i += 2  # saltar separador
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            sections.append(
                {
                    "title": current_title,
                    "description": " ".join(current_desc).strip(),
                    "headers": headers,
                    "rows": rows,
                }
            )
            continue
        if line and not line.startswith("#"):
            current_desc.append(line)
        i += 1
    return {"sections": sections, "raw_markdown": md}


@app.get("/api/benchmarks")
def get_benchmarks() -> dict[str, Any]:
    md_path = PROJECT_ROOT / "outputs" / "results_summary.md"
    fig_path = PROJECT_ROOT / "outputs" / "fig3_escalamiento.png"
    if not md_path.exists():
        return {"available": False, "sections": [], "has_figure": fig_path.exists()}
    md = md_path.read_text(encoding="utf-8")
    parsed = _parse_markdown_tables(md)
    return {"available": True, "has_figure": fig_path.exists(), "figure_url": "/api/benchmarks/fig3", **parsed}


@app.get("/api/benchmarks/fig3")
def get_benchmark_figure() -> FileResponse:
    fig_path = PROJECT_ROOT / "outputs" / "fig3_escalamiento.png"
    if not fig_path.exists():
        raise HTTPException(status_code=404, detail="Figura fig3_escalamiento.png no encontrada.")
    return FileResponse(fig_path, media_type="image/png")
