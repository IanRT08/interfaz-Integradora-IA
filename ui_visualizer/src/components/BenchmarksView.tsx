import { useEffect, useState } from "react";
import { executeCompare, fetchBenchmarks } from "../api";
import {
  BenchmarksPayloadDTO,
  CompareResponseDTO,
  ProfileId,
  ScenarioDetail,
  WeightsConfig,
} from "../types";

interface BenchmarksViewProps {
  scenarioId: string;
  customScenario: ScenarioDetail | null;
  scenarioLabel: string;
  profile: ProfileId;
  weights: WeightsConfig;
  tMax: number;
}

const ALG_NAMES: Record<string, string> = {
  ucs: "UCS",
  greedy: "Búsqueda Avara (h_INEGI)",
  astar_base: "A* Base (h_serv)",
  astar_inegi_dom: "AStar_INEGI_Dom",
};

function cleanMdCell(s: string): string {
  return s
    .replace(/`/g, "")
    .replace(/\*\*/g, "")
    .replace(/\*/g, "")
    .replace(/\\text\{([^}]+)\}/g, "$1")
    .replace(/\\mathrm\{([^}]+)\}/g, "$1")
    .replace(/\\pm/g, "±")
    .replace(/\\in/g, "∈")
    .replace(/\\subset/g, "⊂")
    .replace(/\\sum/g, "∑")
    .replace(/\\rho/g, "ρ")
    .replace(/\\tau/g, "τ")
    .replace(/\\mu/g, "μ")
    .replace(/\\sigma/g, "σ")
    .replace(/\\max/g, "max")
    .replace(/\^\\circ/g, "°")
    .replace(/\\\{/g, "{")
    .replace(/\\\}/g, "}")
    .replace(/_\{([^}]+)\}/g, "_$1")
    .replace(/\^\{([^}]+)\}/g, "^$1")
    .replace(/\$/g, "");
}

export function BenchmarksView({
  scenarioId,
  customScenario,
  scenarioLabel,
  profile,
  weights,
  tMax,
}: BenchmarksViewProps) {
  const [liveComp, setLiveComp] = useState<CompareResponseDTO | null>(null);
  const [runningLive, setRunningLive] = useState(false);
  const [liveErr, setLiveErr] = useState<string | null>(null);
  const [bench, setBench] = useState<BenchmarksPayloadDTO | null>(null);

  useEffect(() => {
    fetchBenchmarks()
      .then(setBench)
      .catch(() => setBench(null));
  }, []);

  const handleRunLive = async () => {
    setRunningLive(true);
    setLiveErr(null);
    try {
      const res = await executeCompare({
        scenarioId,
        scenarioData: customScenario,
        profile,
        weights,
        T_max: tMax,
      });
      setLiveComp(res);
    } catch (err) {
      setLiveErr(err instanceof Error ? err.message : String(err));
    } finally {
      setRunningLive(false);
    }
  };

  return (
    <div className="flex-1 h-full overflow-y-auto bg-[#E8E8E3] p-4 flex flex-col gap-4">
      {/* Bloque superior: Comparativa en vivo de los 4 algoritmos sobre escenario activo */}
      <section className="bg-[#F4F4F0] border border-[#C7AD8D] p-3 flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#C7AD8D] pb-2">
          <div>
            <h2 className="text-[13px] font-semibold uppercase tracking-wider text-[#3B443C]">
              Comparativa Directa en Vivo // 4 Algoritmos Lado a Lado
            </h2>
            <p className="font-tech-mono text-[11px] text-[#6F785B]">
              Escenario activo: {scenarioLabel} · Perfil: {profile} (w_d={weights.w_d.toFixed(2)}, w_s=
              {weights.w_s.toFixed(2)}, w_g={weights.w_g.toFixed(2)}, w_r={weights.w_r.toFixed(2)}) · T_max=
              {tMax.toFixed(1)} min
            </p>
          </div>
          <button
            type="button"
            disabled={runningLive}
            onClick={handleRunLive}
            className="px-3 py-1.5 text-[12px] font-semibold uppercase tracking-wider bg-[#A4066A] text-[#FFFFFF] border border-[#A4066A] rounded-[3px] hover:opacity-95 disabled:opacity-60 cursor-pointer"
          >
            {runningLive ? "Ejecutando 4 algoritmos..." : "Ejecutar comparativa en escenario activo"}
          </button>
        </div>

        {liveErr && (
          <div className="p-2 text-[11.5px] border border-[#955F41] text-[#955F41] bg-[#E8E8E3]">
            {liveErr}
          </div>
        )}

        {liveComp ? (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[11.5px]">
              <thead>
                <tr className="bg-[#3B443C] text-[#E8E8E3]">
                  <th className="p-1.5 text-left border border-[#C7AD8D]">Algoritmo</th>
                  <th className="p-1.5 text-center border border-[#C7AD8D]">Estado</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">Costo C(π)</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">T_busq [ms]</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">T_pre [ms]</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">N_exp</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">N_gen</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">N_dom</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">N_tim</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">|OPEN|_max</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">b*</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">Dist [m]</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">90°/180°</th>
                  <th className="p-1.5 text-right border border-[#C7AD8D]">τ [min]</th>
                </tr>
              </thead>
              <tbody>
                {liveComp.results.map((r) => {
                  const m = r.metrics;
                  const isDom = r.algorithm === "astar_inegi_dom";
                  return (
                    <tr
                      key={r.algorithm}
                      className={isDom ? "bg-[#E8E8E3] font-medium" : "bg-[#F4F4F0]"}
                    >
                      <td className="p-1.5 border border-[#C7AD8D] text-[#3B443C]">
                        {ALG_NAMES[r.algorithm] ?? r.algorithm}
                      </td>
                      <td
                        className={`p-1.5 border border-[#C7AD8D] text-center font-tech-mono ${
                          r.status === "SOLUCION" ? "text-[#585E30]" : "text-[#955F41]"
                        }`}
                      >
                        {r.status}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono text-[#A4066A]">
                        {m.cost != null ? m.cost.toFixed(2) : "—"}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.t_busq_ms.toFixed(3)}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.t_pre_ms.toFixed(3)}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.n_exp.toLocaleString("es-MX")}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.n_gen.toLocaleString("es-MX")}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono text-[#822B57]">
                        {m.n_dom.toLocaleString("es-MX")}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono text-[#822B57]">
                        {m.n_tim.toLocaleString("es-MX")}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.open_max.toLocaleString("es-MX")}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.b_star != null ? m.b_star.toFixed(4) : "—"}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.distance_m != null ? m.distance_m.toFixed(1) : "—"}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.turns_90 != null ? `${m.turns_90} / ${m.returns_180}` : "—"}
                      </td>
                      <td className="p-1.5 border border-[#C7AD8D] text-right font-tech-mono">
                        {m.tau_min != null ? m.tau_min.toFixed(2) : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-2.5 text-[11.5px] text-[#6F785B] bg-[#E8E8E3] border border-[#C7AD8D]">
            Pulsa «Ejecutar comparativa en escenario activo» para medir en tiempo real UCS, Búsqueda Avara, A* Base y AStar_INEGI_Dom con <span className="font-tech-mono">record_trace=False</span>.
          </div>
        )}
      </section>

      {/* Figura 3 de escalamiento (300 DPI IEEE) */}
      {bench?.has_figure && bench.figure_url && (
        <section className="bg-[#F4F4F0] border border-[#C7AD8D] p-3 flex flex-col gap-2">
          <div className="flex items-center justify-between border-b border-[#C7AD8D] pb-1.5">
            <h3 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#3B443C]">
              Figura 3 // Estudio de Escalamiento Estadístico (R = 30 repeticiones, 300 DPI)
            </h3>
            <span className="font-tech-mono text-[10.5px] text-[#6F785B]">
              outputs/fig3_escalamiento.png
            </span>
          </div>
          <div className="bg-white border border-[#C7AD8D] p-2 flex justify-center">
            <img
              src={bench.figure_url}
              alt="Figura 3: Escalamiento N_exp y T_busq variando k de 4 a 20"
              className="max-w-full max-h-[360px] object-contain"
            />
          </div>
        </section>
      )}

      {/* Tablas del benchmark de R=30 repeticiones */}
      {bench?.sections.map((sec, idx) => (
        <section
          key={idx}
          className="bg-[#F4F4F0] border border-[#C7AD8D] p-3 flex flex-col gap-2"
        >
          <div className="border-b border-[#C7AD8D] pb-1.5">
            <h3 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#3B443C]">
              {cleanMdCell(sec.title)}
            </h3>
            {sec.description && (
              <p className="text-[11px] text-[#6F785B] mt-0.5">{cleanMdCell(sec.description)}</p>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[11px]">
              <thead>
                <tr className="bg-[#3B443C] text-[#E8E8E3]">
                  {sec.headers.map((h, hi) => (
                    <th
                      key={hi}
                      className={`p-1.5 border border-[#C7AD8D] ${
                        hi <= 1 ? "text-left" : "text-right"
                      }`}
                    >
                      {cleanMdCell(h)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sec.rows.map((row, ri) => (
                  <tr
                    key={ri}
                    className={ri % 2 === 0 ? "bg-[#F4F4F0]" : "bg-[#E8E8E3]"}
                  >
                    {row.map((cell, ci) => (
                      <td
                        key={ci}
                        className={`p-1.5 border border-[#C7AD8D] ${
                          ci <= 1
                            ? "text-left font-tech-sans text-[#3B443C]"
                            : "text-right font-tech-mono text-[#3B443C]"
                        }`}
                      >
                        {cleanMdCell(cell)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
