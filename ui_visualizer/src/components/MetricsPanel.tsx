import { SolveResponseDTO, TraceEventDTO } from "../types";

interface MetricsPanelProps {
  result: SolveResponseDTO | null;
  animSeconds: number;
  currentEvent: TraceEventDTO | null;
  servedCountLive: number;
  totalRequired: number;
  tMaxActive: number;
}

function fmtNum(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toFixed(digits);
}

function fmtInt(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toLocaleString("es-MX");
}

function formatMaskBits(mask: number, k: number): string {
  const width = Math.min(Math.max(k, 1), 20);
  return "0b" + (mask >>> 0).toString(2).padStart(width, "0");
}

export function MetricsPanel({
  result,
  animSeconds,
  currentEvent,
  servedCountLive,
  totalRequired,
  tMaxActive,
}: MetricsPanelProps) {
  const m = result?.metrics;
  const tauVal =
    result?.status === "SOLUCION"
      ? m?.tau_min ?? 0
      : currentEvent?.tau ?? 0;
  const tMax = m?.T_max ?? tMaxActive;
  const tauRatio = tMax > 0 ? Math.min(1.25, tauVal / tMax) : 0;
  const tauAlert = tauVal > tMax + 1e-6 || result?.status === "SIN_SOLUCION";

  const kTotal = m?.k_total ?? totalRequired;
  const kServed = servedCountLive;
  const kPct = kTotal > 0 ? Math.min(100, (kServed / kTotal) * 100) : 0;

  return (
    <aside className="w-[290px] min-w-[290px] max-w-[290px] h-full bg-[#F4F4F0] border-l border-[#C7AD8D] flex flex-col overflow-y-auto select-none">
      {/* Bloque 1: Tiempos separados */}
      <section className="p-3 border-b border-[#C7AD8D] flex flex-col gap-1.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3B443C]">
            B1 // Tiempos Separados
          </span>
          <span className="font-tech-mono text-[10px] text-[#6F785B]">CPU ≠ UI</span>
        </div>

        <div className="bg-[#E8E8E3] border border-[#C7AD8D] p-2 flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between">
            <span className="text-[11px] text-[#3B443C]">Tiempo de búsqueda (CPU)</span>
            <span className="font-tech-mono text-[12.5px] font-semibold text-[#3B443C]">
              {m ? `${m.t_busq_ms.toFixed(3)} ms` : "—"}
            </span>
          </div>
          <div className="flex items-baseline justify-between">
            <span className="text-[11px] text-[#6F785B]">Preprocesamiento (F-W)</span>
            <span className="font-tech-mono text-[12px] text-[#3B443C]">
              {m ? `${m.t_pre_ms.toFixed(3)} ms` : "—"}
            </span>
          </div>
          <div className="pt-1 border-t border-[#C7AD8D] flex items-baseline justify-between">
            <span className="text-[11px] text-[#6F785B]">Animación en pantalla</span>
            <span className="font-tech-mono text-[12px] font-medium text-[#585E30]">
              {animSeconds.toFixed(2)} s
            </span>
          </div>
        </div>
      </section>

      {/* Bloque 2: Desempeño del algoritmo */}
      <section className="p-3 border-b border-[#C7AD8D] flex flex-col gap-1.5">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3B443C]">
            B2 // Desempeño Algorítmico
          </span>
          {result && (
            <span
              className={`font-tech-mono text-[10px] px-1.5 py-0.5 border ${
                result.status === "SOLUCION"
                  ? "border-[#585E30] text-[#585E30]"
                  : "border-[#955F41] text-[#955F41]"
              }`}
            >
              {result.status}
            </span>
          )}
        </div>

        <div className="grid grid-cols-2 gap-x-2 gap-y-1 text-[11.5px] bg-[#E8E8E3] border border-[#C7AD8D] p-2">
          <span className="text-[#6F785B]">Costo total C(π)</span>
          <span className="font-tech-mono text-right font-semibold text-[#A4066A]">
            {fmtNum(m?.cost, 2)}
          </span>

          <span className="text-[#6F785B]">Pasos de ruta (d)</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {m ? fmtInt(m.depth) : "—"}
          </span>

          <span className="text-[#6F785B]">Expandidos (N_exp)</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {fmtInt(m?.n_exp)}
          </span>

          <span className="text-[#6F785B]">Generados (N_gen)</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {fmtInt(m?.n_gen)}
          </span>

          <span className="text-[#6F785B]">Podas dom. (N_dom)</span>
          <span className="font-tech-mono text-right text-[#822B57]">
            {fmtInt(m?.n_dom)}
          </span>

          <span className="text-[#6F785B]">Podas temp. (N_tim)</span>
          <span className="font-tech-mono text-right text-[#822B57]">
            {fmtInt(m?.n_tim)}
          </span>

          <span className="text-[#6F785B]">Pico |OPEN|_max</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {fmtInt(m?.open_max)}
          </span>

          <span className="text-[#6F785B]">Ramificación b*</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {fmtNum(m?.b_star, 4)}
          </span>
        </div>
      </section>

      {/* Bloque 3: Métricas operativas INEGI */}
      <section className="p-3 border-b border-[#C7AD8D] flex flex-col gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3B443C]">
          B3 // Operación de Campo INEGI
        </span>

        <div className="grid grid-cols-2 gap-x-2 gap-y-1 text-[11.5px] bg-[#E8E8E3] border border-[#C7AD8D] p-2">
          <span className="text-[#6F785B]">Distancia caminada</span>
          <span className="font-tech-mono text-right font-medium text-[#3B443C]">
            {m?.distance_m != null ? `${m.distance_m.toFixed(1)} m` : "—"}
          </span>

          <span className="text-[#6F785B]">Giros 90°</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {fmtInt(m?.turns_90)}
          </span>

          <span className="text-[#6F785B]">Retornos 180°</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {fmtInt(m?.returns_180)}
          </span>

          <span className="text-[#6F785B]">Riesgo vial ∑ρ(e)</span>
          <span className="font-tech-mono text-right text-[#3B443C]">
            {fmtNum(m?.risk, 1)}
          </span>
        </div>

        {/* Barra reloj operativo τ / T_max */}
        <div className="flex flex-col gap-1">
          <div className="flex justify-between text-[11px]">
            <span className="text-[#3B443C]">Jornada τ(s_G) / T_max</span>
            <span
              className={`font-tech-mono font-medium ${
                tauAlert ? "text-[#955F41]" : "text-[#3B443C]"
              }`}
            >
              {m?.tau_min != null
                ? `${m.tau_min.toFixed(2)} / ${tMax.toFixed(1)} min`
                : `${tauVal.toFixed(2)} / ${tMax.toFixed(1)} min`}
            </span>
          </div>
          <div className="w-full h-[7px] bg-[#E8E8E3] border border-[#C7AD8D] overflow-hidden">
            <div
              className="h-full transition-all duration-150"
              style={{
                width: `${Math.min(100, tauRatio * 100)}%`,
                backgroundColor: tauAlert ? "#955F41" : "#585E30",
              }}
            />
          </div>
        </div>

        {/* Barra frentes censados X / k */}
        <div className="flex flex-col gap-1">
          <div className="flex justify-between text-[11px]">
            <span className="text-[#3B443C]">Frentes censados</span>
            <span className="font-tech-mono font-semibold text-[#585E30]">
              {kServed} / {kTotal}
            </span>
          </div>
          <div className="w-full h-[7px] bg-[#E8E8E3] border border-[#C7AD8D] overflow-hidden">
            <div
              className="h-full transition-all duration-150 bg-[#A4066A]"
              style={{ width: `${kPct}%` }}
            />
          </div>
        </div>
      </section>

      {/* Inspector compacto del evento de traza actual */}
      <section className="p-3 flex flex-col gap-1">
        <span className="text-[10.5px] font-semibold uppercase tracking-wider text-[#6F785B]">
          Estado Discreto Actual
        </span>
        {currentEvent ? (
          <div className="bg-[#E8E8E3] border border-[#C7AD8D] p-2 font-tech-mono text-[10.5px] flex flex-col gap-0.5 text-[#3B443C]">
            <div className="flex justify-between">
              <span className="text-[#6F785B]">evento:</span>
              <span className="font-semibold">{currentEvent.kind}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#6F785B]">nodo / v / d_in:</span>
              <span>
                #{currentEvent.node_id} · v={String(currentEvent.v)} · {currentEvent.d_in}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#6F785B]">f / g / h:</span>
              <span>
                {fmtNum(currentEvent.f, 1)} / {currentEvent.g.toFixed(1)} / {fmtNum(currentEvent.h, 1)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#6F785B]">máscara M:</span>
              <span className="truncate max-w-[165px]" title={formatMaskBits(currentEvent.M, kTotal)}>
                {formatMaskBits(currentEvent.M, kTotal)}
              </span>
            </div>
          </div>
        ) : (
          <div className="text-[11px] text-[#6F785B] bg-[#E8E8E3] border border-[#C7AD8D] p-2">
            Ejecuta o avanza el reproductor para inspeccionar <span className="font-tech-mono">(v, d_in, M)</span>.
          </div>
        )}
      </section>
    </aside>
  );
}
