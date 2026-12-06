import { MouseEvent, WheelEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  ArcDTO,
  ScenarioDetail,
  SolveResponseDTO,
  TraceEventDTO,
  VertexDTO,
} from "../types";

interface MapCanvasProps {
  scenario: ScenarioDetail | null;
  solveResult: SolveResponseDTO | null;
  traceCursor: number;
  onServedCountChange?: (served: number) => void;
}

interface HoverInfo {
  x: number;
  y: number;
  kind: "arc" | "vertex";
  arc?: ArcDTO & { reqIndex: number };
  vertex?: VertexDTO;
}

interface ArcGeometry {
  arc: ArcDTO;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  mx: number;
  my: number;
  cx: number;
  cy: number;
  ux: number;
  uy: number;
  nx: number;
  ny: number;
  isRequired: boolean;
  reqIndex: number;
  pairPrimary: boolean;
  streetHasRequiredOrGoal?: boolean;
}

export function MapCanvas({
  scenario,
  solveResult,
  traceCursor,
  onServedCountChange,
}: MapCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStart = useRef({ x: 0, y: 0, px: 0, py: 0 });
  const [hover, setHover] = useState<HoverInfo | null>(null);
  const [showWeights, setShowWeights] = useState(true);

  // Reset encuadre al cambiar de escenario
  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setHover(null);
  }, [scenario?.id]);

  // Geometría proyectada (Y cartesiano hacia arriba -> Y SVG hacia abajo)
  const layout = useMemo(() => {
    if (!scenario || scenario.vertices.length === 0) return null;
    const xs = scenario.vertices.map((v) => v.x);
    const ys = scenario.vertices.map((v) => v.y);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const pad = 48;
    const width = Math.max(120, maxX - minX) + pad * 2;
    const height = Math.max(120, maxY - minY) + pad * 2;

    const toSvgX = (x: number) => x - minX + pad;
    const toSvgY = (y: number) => maxY - y + pad;

    const vMap = new Map<string, { v: VertexDTO; sx: number; sy: number }>();
    for (const v of scenario.vertices) {
      vMap.set(String(v.id), { v, sx: toSvgX(v.x), sy: toSvgY(v.y) });
    }

    const reqIndexMap = new Map<string, number>();
    scenario.required.forEach((rid, idx) => reqIndexMap.set(String(rid), idx));

    // Agrupar arcos paralelos u->v para desplazar laterales
    const parallelCount = new Map<string, number>();
    const seenUndirected = new Set<string>();
    const geometries: ArcGeometry[] = [];

    for (const arc of scenario.arcs) {
      const uNode = vMap.get(String(arc.u));
      const vNode = vMap.get(String(arc.v));
      if (!uNode || !vNode) continue;

      const dirKey = `${arc.u}->${arc.v}`;
      const pIdx = parallelCount.get(dirKey) ?? 0;
      parallelCount.set(dirKey, pIdx + 1);

      const dx = vNode.sx - uNode.sx;
      const dy = vNode.sy - uNode.sy;
      const len = Math.hypot(dx, dy) || 1;
      const ux = dx / len;
      const uy = dy / len;
      // Vector derecha en pantalla (sentido horario alrededor de la manzana derecha)
      const nx = -uy;
      const ny = ux;

      // Desplazamiento lateral a la derecha de la calzada: separa sentidos opuestos y laterales
      const laneOffset = 5.2 + pIdx * 4.2;
      const trimStart = 11.5;
      const trimEnd = 13.5;

      const x1 = uNode.sx + nx * laneOffset + ux * trimStart;
      const y1 = uNode.sy + ny * laneOffset + uy * trimStart;
      const x2 = vNode.sx + nx * laneOffset - ux * trimEnd;
      const y2 = vNode.sy + ny * laneOffset - uy * trimEnd;
      const cx = (uNode.sx + vNode.sx) * 0.5;
      const cy = (uNode.sy + vNode.sy) * 0.5;

      const undKey =
        String(arc.u) < String(arc.v)
          ? `${arc.u}|${arc.v}`
          : `${arc.v}|${arc.u}`;
      const pairPrimary = !seenUndirected.has(undKey) && pIdx === 0;
      if (pairPrimary) seenUndirected.add(undKey);

      const rIdx = reqIndexMap.get(String(arc.id));
      geometries.push({
        arc,
        x1,
        y1,
        x2,
        y2,
        mx: (x1 + x2) * 0.5,
        my: (y1 + y2) * 0.5,
        cx,
        cy,
        ux,
        uy,
        nx,
        ny,
        isRequired: rIdx !== undefined,
        reqIndex: rIdx ?? -1,
        pairPrimary,
      });
    }

    const blocksSvg = scenario.blocks.map((b) => ({
      ...b,
      sx: toSvgX(b.x),
      sy: toSvgY(b.y + b.height),
      sw: b.width,
      sh: b.height,
    }));

    return {
      width,
      height,
      vMap,
      geometries,
      blocksSvg,
      reqIndexMap,
      depotKey: String(scenario.params.depot),
    };
  }, [scenario]);

  // Reconstrucción del estado visual a partir de trace_log[0..traceCursor-1]
  const traceState = useMemo(() => {
    const openArcs = new Set<string>();
    const expandedArcs = new Set<string>();
    const prunedArcs = new Set<string>();
    const openVerts = new Set<string>();
    const expandedVerts = new Set<string>();
    const prunedVerts = new Set<string>();
    let activeMask = 0;
    let goalReached = false;
    let currentEv: TraceEventDTO | null = null;

    if (solveResult && solveResult.trace_log.length > 0 && traceCursor > 0) {
      const limit = Math.min(traceCursor, solveResult.trace_log.length);
      const nodeArc = new Map<number, string | null>();
      for (let i = 0; i < limit; i++) {
        const ev = solveResult.trace_log[i];
        currentEv = ev;
        const aKey = ev.arc !== null && ev.arc !== undefined ? String(ev.arc) : null;
        const vKey = String(ev.v);

        if (ev.kind === "push_open") {
          nodeArc.set(ev.node_id, aKey);
          if (aKey) openArcs.add(aKey);
          openVerts.add(vKey);
        } else if (ev.kind === "pop_expand") {
          const na = aKey ?? nodeArc.get(ev.node_id) ?? null;
          if (na) {
            openArcs.delete(na);
            expandedArcs.add(na);
          }
          openVerts.delete(vKey);
          expandedVerts.add(vKey);
          activeMask = ev.M;
        } else if (ev.kind === "prune_dominance" || ev.kind === "prune_time") {
          const na = aKey ?? nodeArc.get(ev.node_id) ?? null;
          if (na) {
            openArcs.delete(na);
            prunedArcs.add(na);
          }
          prunedVerts.add(vKey);
        } else if (ev.kind === "goal_found") {
          goalReached = true;
          activeMask = ev.M;
        }
      }
    } else if (
      solveResult &&
      solveResult.trace_log.length === 0 &&
      solveResult.status === "SOLUCION"
    ) {
      goalReached = true;
    }

    // Si el cursor llegó al final de una corrida con solución, resaltar ruta óptima
    if (
      solveResult &&
      solveResult.status === "SOLUCION" &&
      traceCursor >= solveResult.trace_log.length &&
      solveResult.trace_log.length > 0
    ) {
      goalReached = true;
    }

    // Conteo de bits encendidos en activeMask
    let popcount = 0;
    let tmp = activeMask >>> 0;
    while (tmp) {
      popcount += tmp & 1;
      tmp >>>= 1;
    }
    if (goalReached && solveResult?.status === "SOLUCION") {
      popcount = solveResult.metrics.k_total;
    }

    const goalArcSteps = new Map<string, number[]>();
    if (goalReached && solveResult?.status === "SOLUCION") {
      for (const st of solveResult.route_steps) {
        const k = String(st.arc_id);
        const arr = goalArcSteps.get(k) ?? [];
        arr.push(st.step);
        goalArcSteps.set(k, arr);
      }
    }

    return {
      openArcs,
      expandedArcs,
      prunedArcs,
      openVerts,
      expandedVerts,
      prunedVerts,
      activeMask,
      servedCount: popcount,
      goalReached,
      goalArcSteps,
      currentEv,
    };
  }, [solveResult, traceCursor]);

  useEffect(() => {
    onServedCountChange?.(traceState.servedCount);
  }, [traceState.servedCount, onServedCountChange]);

  const handleWheel = (e: WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    setZoom((z) => Math.min(4.5, Math.max(0.45, z * factor)));
  };

  const handleMouseDown = (e: MouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    setDragging(true);
    dragStart.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
  };

  const handleMouseMove = (e: MouseEvent<HTMLDivElement>) => {
    if (!dragging) return;
    setPan({
      x: dragStart.current.px + (e.clientX - dragStart.current.x),
      y: dragStart.current.py + (e.clientY - dragStart.current.y),
    });
  };

  const handleMouseUp = () => setDragging(false);

  const showInfeasibleBanner =
    solveResult &&
    (solveResult.status === "SIN_SOLUCION" || solveResult.status === "TIMEOUT") &&
    traceCursor >= solveResult.trace_log.length;

  return (
    <main
      ref={containerRef}
      onWheel={handleWheel}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={() => {
        setDragging(false);
        setHover(null);
      }}
      className="flex-1 h-full relative overflow-hidden bg-[#E8E8E3] select-none"
      style={{ cursor: dragging ? "grabbing" : "grab" }}
    >
      {/* Cuadrícula técnica sutil de fondo */}
      <div
        className="absolute inset-0 pointer-events-none opacity-35"
        style={{
          backgroundImage:
            "linear-gradient(to right, #C7AD8D 1px, transparent 1px), linear-gradient(to bottom, #C7AD8D 1px, transparent 1px)",
          backgroundSize: "32px 32px",
        }}
      />

      {/* Barra flotante superior izquierda: Controles de cámara y etiquetas */}
      <div
        className="absolute top-2.5 left-2.5 z-10 flex items-center gap-1 bg-[#F4F4F0] border border-[#C7AD8D] p-1 rounded-[3px]"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={() => setZoom((z) => Math.min(4.5, z * 1.2))}
          className="px-2 py-0.5 font-tech-mono text-[11px] border border-[#3B443C] text-[#3B443C] hover:bg-[#E8E8E3] rounded-[2px] cursor-pointer"
          title="Acercar"
        >
          +
        </button>
        <button
          type="button"
          onClick={() => setZoom((z) => Math.max(0.45, z / 1.2))}
          className="px-2 py-0.5 font-tech-mono text-[11px] border border-[#3B443C] text-[#3B443C] hover:bg-[#E8E8E3] rounded-[2px] cursor-pointer"
          title="Alejar"
        >
          −
        </button>
        <button
          type="button"
          onClick={() => {
            setZoom(1);
            setPan({ x: 0, y: 0 });
          }}
          className="px-2 py-0.5 text-[11px] border border-[#3B443C] text-[#3B443C] hover:bg-[#E8E8E3] rounded-[2px] cursor-pointer"
        >
          Encuadrar 1:1
        </button>
        <button
          type="button"
          onClick={() => setShowWeights((s) => !s)}
          className={`px-2 py-0.5 text-[11px] border rounded-[2px] cursor-pointer ${
            showWeights
              ? "bg-[#3B443C] text-[#E8E8E3] border-[#3B443C]"
              : "bg-transparent text-[#3B443C] border-[#3B443C]"
          }`}
        >
          Cotas d(e)
        </button>
        <span className="px-1.5 font-tech-mono text-[10.5px] text-[#6F785B]">
          {Math.round(zoom * 100)}%
        </span>
      </div>

      {/* Aviso técnico inequívoco SIN SOLUCIÓN FACTIBLE */}
      {showInfeasibleBanner && (
        <div
          onMouseDown={(e) => e.stopPropagation()}
          className="absolute top-2.5 right-2.5 left-[295px] z-20 bg-[#F4F4F0] border-2 border-[#955F41] px-3 py-2 flex items-start gap-2.5"
        >
          <span className="font-tech-mono font-bold text-[12px] px-1.5 py-0.5 bg-[#955F41] text-[#FFFFFF] shrink-0">
            {solveResult.status === "TIMEOUT" ? "TIMEOUT" : "SIN SOLUCIÓN FACTIBLE"}
          </span>
          <div className="text-[11.5px] text-[#3B443C] leading-snug">
            <span className="font-semibold text-[#955F41]">Diagnóstico del motor: </span>
            <span>{solveResult.reason}</span>
          </div>
        </div>
      )}

      {/* Lienzo SVG principal */}
      {layout && scenario && (
        <div
          className="w-full h-full flex items-center justify-center"
          style={{
            transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
            transformOrigin: "center center",
          }}
        >
          <svg
            viewBox={`0 0 ${layout.width} ${layout.height}`}
            className="w-[92%] h-[88%] overflow-visible"
          >
            <defs>
              {(
                [
                  ["arrow-muted", "#6F785B"],
                  ["arrow-req", "#585E30"],
                  ["arrow-open", "#C2996C"],
                  ["arrow-exp", "#888D60"],
                  ["arrow-pruned", "#822B57"],
                  ["arrow-blocked", "#955F41"],
                  ["arrow-goal", "#A4066A"],
                ] as const
              ).map(([id, color]) => (
                <marker
                  key={id}
                  id={id}
                  viewBox="0 0 10 10"
                  refX="8.2"
                  refY="5"
                  markerWidth="5.2"
                  markerHeight="5.2"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill={color} />
                </marker>
              ))}
            </defs>

            {/* 1. Manzanas urbanas */}
            <g>
              {layout.blocksSvg.map((b) => (
                <g key={b.id}>
                  <rect
                    x={b.sx}
                    y={b.sy}
                    width={b.sw}
                    height={b.sh}
                    fill="#C7AD8D"
                    fillOpacity={b.is_upm ? 0.48 : 0.35}
                    stroke="#888D60"
                    strokeWidth={b.is_upm ? 1.4 : 1.0}
                  />
                  <text
                    x={b.sx + b.sw / 2}
                    y={b.sy + b.sh / 2}
                    textAnchor="middle"
                    dominantBaseline="central"
                    fill="#3B443C"
                    fontSize={b.sw < 48 ? 7.2 : 8.6}
                    className="font-tech-mono font-medium pointer-events-none"
                  >
                    {b.id}
                    {b.is_upm && b.sw >= 54 ? "·UPM" : ""}
                  </text>
                </g>
              ))}
            </g>

            {/* 2. Arcos dirigidos (calzadas, frentes, bloqueos, estados de búsqueda) */}
            <g>
              {layout.geometries.map((g) => {
                const aKey = String(g.arc.id);
                const isBlocked = !g.arc.transitable;
                const goalSteps = traceState.goalArcSteps.get(aKey);
                const isGoalArc = Boolean(goalSteps && goalSteps.length > 0);
                const isServedBit =
                  g.isRequired &&
                  ((traceState.activeMask >>> g.reqIndex) & 1) === 1;
                const isOpen = traceState.openArcs.has(aKey);
                const isExpanded = traceState.expandedArcs.has(aKey);
                const isPruned = traceState.prunedArcs.has(aKey);

                let stroke = "#6F785B";
                let strokeWidth = g.arc.kind === "avenida" ? 1.6 : 1.05;
                let dash: string | undefined =
                  g.arc.kind === "lateral" ? "2,2" : undefined;
                let opacity = 0.55;
                let marker = "url(#arrow-muted)";

                if (isBlocked) {
                  stroke = "#955F41";
                  strokeWidth = 1.8;
                  dash = "4,3";
                  opacity = 0.92;
                  marker = "url(#arrow-blocked)";
                } else if (isGoalArc) {
                  stroke = "#A4066A";
                  strokeWidth = 3.1;
                  dash = undefined;
                  opacity = 1.0;
                  marker = "url(#arrow-goal)";
                } else if (isOpen) {
                  stroke = "#C2996C";
                  strokeWidth = 2.4;
                  dash = undefined;
                  opacity = 1.0;
                  marker = "url(#arrow-open)";
                } else if (isExpanded || isServedBit) {
                  stroke = "#888D60";
                  strokeWidth = g.isRequired ? 2.4 : 1.8;
                  dash = undefined;
                  opacity = 0.95;
                  marker = "url(#arrow-exp)";
                } else if (isPruned) {
                  stroke = "#822B57";
                  strokeWidth = 1.75;
                  dash = "3.5,2.5";
                  opacity = 0.9;
                  marker = "url(#arrow-pruned)";
                } else if (g.isRequired) {
                  stroke = "#585E30";
                  strokeWidth = 2.35;
                  dash = undefined;
                  opacity = 0.98;
                  marker = "url(#arrow-req)";
                }

                return (
                  <g
                    key={aKey}
                    onMouseEnter={(e) => {
                      const rect = containerRef.current?.getBoundingClientRect();
                      setHover({
                        x: e.clientX - (rect?.left ?? 0),
                        y: e.clientY - (rect?.top ?? 0),
                        kind: "arc",
                        arc: { ...g.arc, reqIndex: g.reqIndex },
                      });
                    }}
                    onMouseLeave={() => setHover(null)}
                    className="cursor-pointer"
                  >
                    {/* Área invisible amplia para facilitar hover técnico */}
                    <line
                      x1={g.x1}
                      y1={g.y1}
                      x2={g.x2}
                      y2={g.y2}
                      stroke="transparent"
                      strokeWidth={8}
                    />
                    <line
                      x1={g.x1}
                      y1={g.y1}
                      x2={g.x2}
                      y2={g.y2}
                      stroke={stroke}
                      strokeWidth={strokeWidth}
                      strokeDasharray={dash}
                      strokeOpacity={opacity}
                      markerEnd={marker}
                    />

                    {/* Marca × en calles bloqueadas (centrada sobre el eje vial) */}
                    {isBlocked && g.pairPrimary && (
                      <g
                        transform={`translate(${g.cx}, ${g.cy})`}
                        className="pointer-events-none"
                      >
                        <rect
                          x={-5.2}
                          y={-5.2}
                          width={10.4}
                          height={10.4}
                          fill="#F4F4F0"
                          stroke="#955F41"
                          strokeWidth={1}
                        />
                        <text
                          x={0}
                          y={0.4}
                          textAnchor="middle"
                          dominantBaseline="central"
                          fill="#955F41"
                          fontSize={9}
                          fontWeight={700}
                          className="font-tech-mono"
                        >
                          ×
                        </text>
                      </g>
                    )}

                    {/* Marca × discreta sobre arcos descartados por dominancia/tiempo */}
                    {!isBlocked && isPruned && !isGoalArc && !isExpanded && !g.isRequired && (
                      <text
                        x={g.mx + g.ux * 7}
                        y={g.my + g.uy * 7}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fill="#822B57"
                        fontSize={8}
                        fontWeight={700}
                        className="font-tech-mono pointer-events-none"
                      >
                        ×
                      </text>
                    )}

                    {/* Etiqueta de frente requerido R1..Rk (sobre el propio carril a 30% del avance, lejos del centro de manzana y de la cota d(e)) */}
                    {g.isRequired && !isGoalArc && (
                      <g
                        transform={`translate(${g.mx - g.ux * 9 + g.nx * 3.2}, ${
                          g.my - g.uy * 9 + g.ny * 3.2
                        })`}
                        className="pointer-events-none"
                      >
                        <rect
                          x={-6.4}
                          y={-4.1}
                          width={12.8}
                          height={8.2}
                          rx={1.2}
                          fill={isServedBit ? "#888D60" : "#585E30"}
                        />
                        <text
                          x={0}
                          y={0.2}
                          textAnchor="middle"
                          dominantBaseline="central"
                          fill="#F4F4F0"
                          fontSize={5.8}
                          fontWeight={600}
                          className="font-tech-mono"
                        >
                          R{g.reqIndex + 1}
                        </text>
                      </g>
                    )}

                    {/* Cota de longitud d(e) en metros (en el camellón central entre ambos carriles, desplazada +9px sobre el eje para no tocar R_i ni pasos) */}
                    {showWeights && g.pairPrimary && !isBlocked && (
                      <text
                        x={g.cx + g.ux * 7.5}
                        y={g.cy + g.uy * 7.5}
                        textAnchor="middle"
                        dominantBaseline="central"
                        fill="#6F785B"
                        fontSize={5.9}
                        stroke="#E8E8E3"
                        strokeWidth={2.0}
                        paintOrder="stroke"
                        className="font-tech-mono pointer-events-none"
                      >
                        {Math.round(g.arc.d)}m
                      </text>
                    )}

                    {/* Numeración de pasos sobre la ruta óptima final (sobre el carril recorrido, sin invadir la manzana ni chocar con la cota central) */}
                    {isGoalArc && goalSteps && (
                      <g
                        transform={`translate(${g.mx - g.ux * 8 + g.nx * 2.5}, ${
                          g.my - g.uy * 8 + g.ny * 2.5
                        })`}
                        className="pointer-events-none"
                      >
                        <rect
                          x={goalSteps.length > 1 ? -9.5 : -6.0}
                          y={-4.4}
                          width={goalSteps.length > 1 ? 19 : 12.0}
                          height={8.8}
                          rx={1.2}
                          fill="#A4066A"
                          stroke="#F4F4F0"
                          strokeWidth={0.7}
                        />
                        <text
                          x={0}
                          y={0.2}
                          textAnchor="middle"
                          dominantBaseline="central"
                          fill="#FFFFFF"
                          fontSize={5.9}
                          fontWeight={600}
                          className="font-tech-mono"
                        >
                          {goalSteps.join(",")}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}
            </g>

            {/* 3. Intersecciones y origen/cierre v_ini / v_fin */}
            <g>
              {Array.from(layout.vMap.entries()).map(([vKey, item]) => {
                const isDepot = vKey === layout.depotKey;
                const isCurrent =
                  traceState.currentEv && String(traceState.currentEv.v) === vKey;
                const isOpenV = traceState.openVerts.has(vKey);
                const isExpV = traceState.expandedVerts.has(vKey);
                const isDeadEnd = item.v.kind === "fondo_privada";

                let fill = "#F4F4F0";
                let stroke = "#3B443C";
                let r = isDeadEnd ? 6.2 : 6.8;

                if (isDepot) {
                  fill = "#A4066A";
                  stroke = "#3B443C";
                  r = 8.4;
                } else if (isCurrent) {
                  fill = "#3B443C";
                  stroke = "#A4066A";
                  r = 7.8;
                } else if (isOpenV) {
                  fill = "#C2996C";
                  stroke = "#3B443C";
                } else if (isExpV) {
                  fill = "#888D60";
                  stroke = "#3B443C";
                }

                return (
                  <g
                    key={vKey}
                    transform={`translate(${item.sx}, ${item.sy})`}
                    onMouseEnter={(e) => {
                      const rect = containerRef.current?.getBoundingClientRect();
                      setHover({
                        x: e.clientX - (rect?.left ?? 0),
                        y: e.clientY - (rect?.top ?? 0),
                        kind: "vertex",
                        vertex: item.v,
                      });
                    }}
                    onMouseLeave={() => setHover(null)}
                    className="cursor-pointer"
                  >
                    <circle
                      r={r}
                      fill={fill}
                      stroke={stroke}
                      strokeWidth={isDepot || isCurrent ? 1.8 : 1.1}
                    />
                    <text
                      x={0}
                      y={0.4}
                      textAnchor="middle"
                      dominantBaseline="central"
                      fill={
                        isDepot || isCurrent || isExpV
                          ? "#FFFFFF"
                          : "#3B443C"
                      }
                      fontSize={6.8}
                      fontWeight={600}
                      className="font-tech-mono pointer-events-none"
                    >
                      {String(item.v.id)}
                    </text>

                    {isDepot && (
                      <g transform="translate(0, 14.5)" className="pointer-events-none">
                        <rect
                          x={-24}
                          y={-5.5}
                          width={48}
                          height={11}
                          rx={1.5}
                          fill="#3B443C"
                          stroke="#C7AD8D"
                          strokeWidth={0.7}
                        />
                        <text
                          x={0}
                          y={0.3}
                          textAnchor="middle"
                          dominantBaseline="central"
                          fill="#E8E8E3"
                          fontSize={6.5}
                          fontWeight={600}
                          className="font-tech-mono"
                        >
                          v_ini/v_fin
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}
            </g>
          </svg>
        </div>
      )}

      {/* Tooltip técnico compacto */}
      {hover && (
        <div
          style={{
            left: Math.min(hover.x + 14, (containerRef.current?.clientWidth ?? 600) - 210),
            top: Math.max(8, hover.y - 10),
          }}
          className="absolute z-30 pointer-events-none bg-[#F4F4F0] border border-[#3B443C] px-2.5 py-1.5 text-[11px] text-[#3B443C] min-w-[185px]"
        >
          {hover.kind === "arc" && hover.arc && (
            <div className="font-tech-mono flex flex-col gap-0.5">
              <div className="font-semibold border-b border-[#C7AD8D] pb-0.5 flex justify-between">
                <span>
                  Arco #{String(hover.arc.id)} ({String(hover.arc.u)}→{String(hover.arc.v)})
                </span>
                <span>θ={hover.arc.theta}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6F785B]">d(e):</span>
                <span>{hover.arc.d.toFixed(1)} m</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6F785B]">t_serv(e):</span>
                <span>{hover.arc.t_serv.toFixed(1)} min</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6F785B]">riesgo ρ(e):</span>
                <span>{hover.arc.rho.toFixed(1)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6F785B]">estado vial:</span>
                <span className={hover.arc.transitable ? "text-[#585E30]" : "text-[#955F41]"}>
                  {!hover.arc.transitable
                    ? "BLOQUEADO"
                    : hover.arc.reqIndex >= 0
                    ? `FRENTE R${hover.arc.reqIndex + 1} (${hover.arc.label ?? ""})`
                    : hover.arc.kind}
                </span>
              </div>
            </div>
          )}

          {hover.kind === "vertex" && hover.vertex && (
            <div className="font-tech-mono flex flex-col gap-0.5">
              <div className="font-semibold border-b border-[#C7AD8D] pb-0.5">
                Intersección v = {String(hover.vertex.id)}
              </div>
              <div className="flex justify-between">
                <span className="text-[#6F785B]">coord (x, y):</span>
                <span>
                  ({hover.vertex.x.toFixed(0)}, {hover.vertex.y.toFixed(0)}) m
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#6F785B]">tipo:</span>
                <span>{hover.vertex.kind}</span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Leyenda técnica compacta inferior */}
      <div
        onMouseDown={(e) => e.stopPropagation()}
        className="absolute bottom-2.5 left-2.5 right-2.5 z-10 bg-[#F4F4F0] border border-[#C7AD8D] px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-2 text-[10.5px]"
      >
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3.5 h-[3px] bg-[#585E30] inline-block" />
            <span>Frente pendiente (↻)</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3.5 h-[3px] bg-[#C2996C] inline-block" />
            <span>Frontera OPEN</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3.5 h-[3px] bg-[#888D60] inline-block" />
            <span>Expandido / Censado</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3.5 h-0 border-t-2 border-dashed border-[#822B57] inline-block" />
            <span>Podado (Dom / T_max) ×</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3.5 h-0 border-t-2 border-dashed border-[#955F41] inline-block" />
            <span>Bloqueo vial ×</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3.5 h-[3.5px] bg-[#A4066A] inline-block" />
            <span className="font-semibold text-[#A4066A]">Ruta óptima π*</span>
          </span>
        </div>
        <span className="font-tech-mono text-[10px] text-[#6F785B]">
          Rueda: zoom · Arrastrar: pan
        </span>
      </div>
    </main>
  );
}
