import { ChangeEvent, useRef } from "react";
import {
  AlgorithmId,
  ProfileId,
  ScenarioSummary,
  WeightsConfig,
} from "../types";

interface ControlPanelProps {
  scenarios: ScenarioSummary[];
  selectedScenarioId: string;
  customFileName: string | null;
  onSelectScenario: (id: string) => void;
  onUploadJson: (file: File) => void;
  algorithm: AlgorithmId;
  onSelectAlgorithm: (alg: AlgorithmId) => void;
  profile: ProfileId;
  onSelectProfile: (prof: ProfileId) => void;
  weights: WeightsConfig;
  onChangeWeight: (key: keyof WeightsConfig, val: number) => void;
  tMax: number;
  onChangeTMax: (val: number) => void;
  onExecuteSearch: () => void;
  isSolving: boolean;
  // Reproductor de traza
  traceCount: number;
  traceCursor: number;
  isPlaying: boolean;
  speedEps: number;
  onTogglePlay: () => void;
  onStepBack: () => void;
  onStepForward: () => void;
  onJumpEnd: () => void;
  onResetTrace: () => void;
  onScrubTrace: (idx: number) => void;
  onChangeSpeed: (eps: number) => void;
  errorMsg: string | null;
}

const ALGO_OPTIONS: Array<{ id: AlgorithmId; label: string; tag: string }> = [
  { id: "ucs", label: "UCS (Costo Uniforme)", tag: "f = g" },
  { id: "greedy", label: "Búsqueda Avara", tag: "f = h_INEGI" },
  { id: "astar_base", label: "A* Base", tag: "g + h_serv" },
  { id: "astar_inegi_dom", label: "AStar_INEGI_Dom", tag: "g + h_INEGI + Dom" },
];

const PROFILE_OPTIONS: Array<{ id: ProfileId; label: string }> = [
  { id: "rapida", label: "Más rápida" },
  { id: "menos_vueltas", label: "Menos vueltas" },
  { id: "resguardo", label: "Resguardo vial" },
];

export function ControlPanel(props: ControlPanelProps) {
  const fileRef = useRef<HTMLInputElement | null>(null);

  const handleFile = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) {
      props.onUploadJson(f);
      e.target.value = "";
    }
  };

  const hasTrace = props.traceCount > 0;

  return (
    <aside className="w-[290px] min-w-[290px] max-w-[290px] h-full bg-[#F4F4F0] border-r border-[#C7AD8D] flex flex-col overflow-y-auto select-none">
      {/* 1. Escenario */}
      <section className="p-3 border-b border-[#C7AD8D] flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3B443C]">
            01 // Escenario Cartográfico
          </span>
          {props.customFileName && (
            <span className="font-tech-mono text-[10px] px-1.5 py-0.5 border border-[#888D60] text-[#585E30]">
              LOCAL
            </span>
          )}
        </div>

        <select
          aria-label="Selector de escenario"
          value={props.customFileName ? "__custom__" : props.selectedScenarioId}
          onChange={(e) => {
            if (e.target.value !== "__custom__") {
              props.onSelectScenario(e.target.value);
            }
          }}
          className="w-full px-2 py-1.5 text-[12px] bg-[#E8E8E3] text-[#3B443C] border border-[#C7AD8D] rounded-[3px] focus:outline-none focus:border-[#3B443C]"
        >
          {props.customFileName && (
            <option value="__custom__">[JSON] {props.customFileName}</option>
          )}
          {props.scenarios.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} (k={s.k}, |V|={s.n_vertices})
            </option>
          ))}
        </select>

        <input
          ref={fileRef}
          type="file"
          accept=".json,application/json"
          onChange={handleFile}
          className="hidden"
        />
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          className="w-full py-1 px-2 text-[11px] font-medium text-[#3B443C] bg-transparent border border-[#3B443C] rounded-[3px] hover:bg-[#E8E8E3] cursor-pointer"
        >
          Importar archivo .json local
        </button>
      </section>

      {/* 2. Algoritmo */}
      <section className="p-3 border-b border-[#C7AD8D] flex flex-col gap-1.5">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3B443C]">
          02 // Estrategia de Búsqueda
        </span>
        <div className="flex flex-col gap-1">
          {ALGO_OPTIONS.map((opt) => {
            const selected = props.algorithm === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => props.onSelectAlgorithm(opt.id)}
                className={`w-full px-2 py-1 text-left rounded-[3px] border flex items-center justify-between cursor-pointer ${
                  selected
                    ? "bg-[#3B443C] text-[#E8E8E3] border-[#3B443C]"
                    : "bg-[#E8E8E3] text-[#3B443C] border-[#C7AD8D] hover:border-[#3B443C]"
                }`}
              >
                <span className="text-[11.5px] font-medium">{opt.label}</span>
                <span
                  className={`font-tech-mono text-[10px] ${
                    selected ? "text-[#C7AD8D]" : "text-[#6F785B]"
                  }`}
                >
                  {opt.tag}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* 3. Perfil operativo + Pesos + T_max */}
      <section className="p-3 border-b border-[#C7AD8D] flex flex-col gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3B443C]">
          03 // Perfil Operativo y Pesos
        </span>

        <div className="grid grid-cols-3 gap-1">
          {PROFILE_OPTIONS.map((p) => {
            const active = props.profile === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => props.onSelectProfile(p.id)}
                className={`py-1 px-1 text-[10.5px] font-medium rounded-[3px] border text-center cursor-pointer ${
                  active
                    ? "bg-[#3B443C] text-[#E8E8E3] border-[#3B443C]"
                    : "bg-transparent text-[#3B443C] border-[#3B443C] hover:bg-[#E8E8E3]"
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-col gap-1.5 pt-0.5">
          {(
            [
              { key: "w_d", label: "w_d (distancia)", min: 0.05, max: 2.0, step: 0.05 },
              { key: "w_s", label: "w_s (servicio)", min: 0.0, max: 2.0, step: 0.05 },
              { key: "w_g", label: "w_g (giros φ)", min: 0.0, max: 2.0, step: 0.05 },
              { key: "w_r", label: "w_r (riesgo ρ)", min: 0.0, max: 2.0, step: 0.05 },
            ] as const
          ).map((sl) => (
            <div key={sl.key} className="flex flex-col gap-0.5">
              <div className="flex justify-between text-[11px]">
                <span className="text-[#3B443C]">{sl.label}</span>
                <span className="font-tech-mono font-medium text-[#3B443C]">
                  {props.weights[sl.key].toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                min={sl.min}
                max={sl.max}
                step={sl.step}
                value={props.weights[sl.key]}
                onChange={(e) => props.onChangeWeight(sl.key, parseFloat(e.target.value))}
                className="gis-slider w-full"
              />
            </div>
          ))}

          <div className="pt-1 border-t border-[#C7AD8D]/60 flex items-center justify-between gap-2">
            <label htmlFor="tmax-input" className="text-[11px] font-medium text-[#3B443C]">
              Jornada T_max [min]
            </label>
            <input
              id="tmax-input"
              type="number"
              min={1}
              max={600}
              step={0.5}
              value={props.tMax}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                if (!Number.isNaN(v) && v > 0) props.onChangeTMax(v);
              }}
              className="w-20 px-1.5 py-0.5 text-right font-tech-mono text-[12px] bg-[#E8E8E3] border border-[#C7AD8D] rounded-[3px] text-[#3B443C] focus:outline-none focus:border-[#3B443C]"
            />
          </div>
        </div>

        {/* ÚNICO BOTÓN PRIMARIO SÓLIDO #A4066A */}
        <button
          type="button"
          disabled={props.isSolving}
          onClick={props.onExecuteSearch}
          className="w-full py-2 px-3 mt-1 text-[12px] font-semibold uppercase tracking-wider bg-[#A4066A] text-[#FFFFFF] border border-[#A4066A] rounded-[3px] hover:opacity-95 disabled:opacity-60 cursor-pointer"
        >
          {props.isSolving ? "Calculando en motor..." : "Ejecutar búsqueda"}
        </button>

        {props.errorMsg && (
          <div className="p-1.5 text-[11px] bg-[#E8E8E3] border border-[#955F41] text-[#955F41]">
            {props.errorMsg}
          </div>
        )}
      </section>

      {/* 4. Reproductor de trace_log */}
      <section className="p-3 flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#3B443C]">
            04 // Reproducción trace_log
          </span>
          <span className="font-tech-mono text-[10.5px] text-[#6F785B]">
            {props.traceCursor} / {props.traceCount}
          </span>
        </div>

        <input
          type="range"
          min={0}
          max={Math.max(0, props.traceCount)}
          step={1}
          disabled={!hasTrace}
          value={props.traceCursor}
          onChange={(e) => props.onScrubTrace(parseInt(e.target.value, 10))}
          className="gis-slider w-full"
          aria-label="Posición de traza"
        />

        <div className="grid grid-cols-5 gap-1">
          <button
            type="button"
            disabled={!hasTrace}
            onClick={props.onResetTrace}
            title="Reiniciar traza"
            className="py-1 px-1 text-[10.5px] font-medium text-[#3B443C] bg-transparent border border-[#3B443C] rounded-[3px] hover:bg-[#E8E8E3] disabled:opacity-40 cursor-pointer"
          >
            Reiniciar
          </button>
          <button
            type="button"
            disabled={!hasTrace || props.traceCursor <= 0}
            onClick={props.onStepBack}
            title="Paso atrás"
            className="py-1 px-1 text-[10.5px] font-tech-mono font-medium text-[#3B443C] bg-transparent border border-[#3B443C] rounded-[3px] hover:bg-[#E8E8E3] disabled:opacity-40 cursor-pointer"
          >
            -1
          </button>
          <button
            type="button"
            disabled={!hasTrace}
            onClick={props.onTogglePlay}
            className="py-1 px-1 text-[10.5px] font-semibold text-[#3B443C] bg-transparent border border-[#3B443C] rounded-[3px] hover:bg-[#E8E8E3] disabled:opacity-40 cursor-pointer"
          >
            {props.isPlaying ? "Pausa" : "Play"}
          </button>
          <button
            type="button"
            disabled={!hasTrace || props.traceCursor >= props.traceCount}
            onClick={props.onStepForward}
            title="Paso adelante"
            className="py-1 px-1 text-[10.5px] font-tech-mono font-medium text-[#3B443C] bg-transparent border border-[#3B443C] rounded-[3px] hover:bg-[#E8E8E3] disabled:opacity-40 cursor-pointer"
          >
            +1
          </button>
          <button
            type="button"
            disabled={!hasTrace || props.traceCursor >= props.traceCount}
            onClick={props.onJumpEnd}
            title="Ir al final"
            className="py-1 px-1 text-[10.5px] font-medium text-[#3B443C] bg-transparent border border-[#3B443C] rounded-[3px] hover:bg-[#E8E8E3] disabled:opacity-40 cursor-pointer"
          >
            Final
          </button>
        </div>

        <div className="flex flex-col gap-0.5 pt-0.5">
          <div className="flex justify-between text-[11px]">
            <span className="text-[#6F785B]">Velocidad de eventos</span>
            <span className="font-tech-mono font-medium text-[#3B443C]">
              {props.speedEps}x ({props.speedEps} ev/s)
            </span>
          </div>
          <input
            type="range"
            min={1}
            max={100}
            step={1}
            value={props.speedEps}
            onChange={(e) => props.onChangeSpeed(parseInt(e.target.value, 10))}
            className="gis-slider w-full"
          />
        </div>
      </section>
    </aside>
  );
}
