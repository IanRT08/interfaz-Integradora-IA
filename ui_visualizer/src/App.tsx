import { useCallback, useEffect, useRef, useState } from "react";
import {
  executeSolve,
  fetchCatalog,
  fetchScenario,
  validateCustomScenario,
} from "./api";
import { BenchmarksView } from "./components/BenchmarksView";
import { ControlPanel } from "./components/ControlPanel";
import { MapCanvas } from "./components/MapCanvas";
import { MethodologyView } from "./components/MethodologyView";
import { MetricsPanel } from "./components/MetricsPanel";
import { TopBar } from "./components/TopBar";
import {
  AlgorithmId,
  ProfileId,
  ScenarioDetail,
  ScenarioSummary,
  SolveResponseDTO,
  ViewTab,
  WeightsConfig,
} from "./types";

const DEFAULT_PROFILES: Record<ProfileId, WeightsConfig> = {
  rapida: { w_d: 1.0, w_s: 1.0, w_g: 0.05, w_r: 0.1, name: "rapida" },
  menos_vueltas: { w_d: 0.4, w_s: 0.5, w_g: 1.0, w_r: 0.2, name: "menos_vueltas" },
  resguardo: { w_d: 0.5, w_s: 0.5, w_g: 0.6, w_r: 1.0, name: "resguardo" },
};

export function App() {
  const [activeView, setActiveView] = useState<ViewTab>("simulador");
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [profiles, setProfiles] =
    useState<Record<ProfileId, WeightsConfig>>(DEFAULT_PROFILES);

  const [selectedScenarioId, setSelectedScenarioId] = useState<string>(
    "nivel1_ageb_regular"
  );
  const [scenarioDetail, setScenarioDetail] = useState<ScenarioDetail | null>(null);
  const [customScenario, setCustomScenario] = useState<ScenarioDetail | null>(null);
  const [customFileName, setCustomFileName] = useState<string | null>(null);

  const [algorithm, setAlgorithm] = useState<AlgorithmId>("astar_inegi_dom");
  const [profile, setProfile] = useState<ProfileId>("menos_vueltas");
  const [weights, setWeights] = useState<WeightsConfig>(
    DEFAULT_PROFILES.menos_vueltas
  );
  const [tMax, setTMax] = useState<number>(72.7);

  const [solveResult, setSolveResult] = useState<SolveResponseDTO | null>(null);
  const [isSolving, setIsSolving] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Reproductor discreto de trace_log + reloj exclusivo de animación UI
  const [traceCursor, setTraceCursor] = useState<number>(0);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [speedEps, setSpeedEps] = useState<number>(25);
  const [animSeconds, setAnimSeconds] = useState<number>(0);
  const [servedCountLive, setServedCountLive] = useState<number>(0);

  const lastTickRef = useRef<number | null>(null);
  const carryEventsRef = useRef<number>(0);

  // Cargar catálogo inicial
  useEffect(() => {
    let mounted = true;
    fetchCatalog()
      .then(async (cat) => {
        if (!mounted) return;
        setScenarios(cat.scenarios);
        setProfiles(cat.profiles);
        const firstId = cat.scenarios[0]?.id ?? "nivel1_ageb_regular";
        setSelectedScenarioId(firstId);
        const detail = await fetchScenario(firstId);
        if (!mounted) return;
        setScenarioDetail(detail);
        setTMax(detail.params.T_max);
      })
      .catch((err) => {
        if (mounted) setErrorMsg(`Error conectando con API: ${err.message}`);
      });
    return () => {
      mounted = false;
    };
  }, []);

  // Bucle RAF independiente para animar trace_log y acumular tiempo de pantalla
  useEffect(() => {
    if (!isPlaying || !solveResult) {
      lastTickRef.current = null;
      return;
    }
    const total = solveResult.trace_log.length;
    if (traceCursor >= total) {
      setIsPlaying(false);
      return;
    }

    let rafId = 0;
    const step = (now: number) => {
      if (lastTickRef.current === null) {
        lastTickRef.current = now;
      }
      const dtSec = Math.min(0.1, (now - lastTickRef.current) / 1000);
      lastTickRef.current = now;

      setAnimSeconds((prev) => prev + dtSec);
      carryEventsRef.current += dtSec * speedEps;
      const advance = Math.floor(carryEventsRef.current);

      if (advance >= 1) {
        carryEventsRef.current -= advance;
        setTraceCursor((prev) => {
          const next = Math.min(total, prev + advance);
          if (next >= total) {
            setIsPlaying(false);
          }
          return next;
        });
      }
      rafId = requestAnimationFrame(step);
    };

    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [isPlaying, speedEps, solveResult, traceCursor]);

  const handleSelectScenario = useCallback(async (id: string) => {
    setErrorMsg(null);
    setIsPlaying(false);
    setCustomScenario(null);
    setCustomFileName(null);
    setSelectedScenarioId(id);
    setSolveResult(null);
    setTraceCursor(0);
    setAnimSeconds(0);
    setServedCountLive(0);
    try {
      const detail = await fetchScenario(id);
      setScenarioDetail(detail);
      setTMax(detail.params.T_max);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const handleUploadJson = useCallback(async (file: File) => {
    setErrorMsg(null);
    setIsPlaying(false);
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const validated = await validateCustomScenario(parsed);
      setCustomScenario(validated);
      setCustomFileName(file.name);
      setScenarioDetail(validated);
      setTMax(validated.params.T_max);
      setSolveResult(null);
      setTraceCursor(0);
      setAnimSeconds(0);
      setServedCountLive(0);
    } catch (err) {
      setErrorMsg(
        `Archivo JSON inválido: ${err instanceof Error ? err.message : String(err)}`
      );
    }
  }, []);

  const handleSelectProfile = (prof: ProfileId) => {
    setProfile(prof);
    const p = profiles[prof] ?? DEFAULT_PROFILES[prof];
    setWeights({ ...p, name: prof });
  };

  const handleChangeWeight = (key: keyof WeightsConfig, val: number) => {
    setWeights((prev) => ({ ...prev, [key]: val, name: "custom" }));
  };

  const handleExecuteSearch = async () => {
    setIsSolving(true);
    setIsPlaying(false);
    setErrorMsg(null);
    setAnimSeconds(0);
    carryEventsRef.current = 0;
    try {
      const res = await executeSolve({
        scenarioId: selectedScenarioId,
        scenarioData: customScenario,
        algorithm,
        profile,
        weights,
        T_max: tMax,
        recordTrace: true,
      });
      setSolveResult(res);
      if (res.trace_log.length > 0) {
        setTraceCursor(0);
        setIsPlaying(true);
      } else {
        setTraceCursor(0);
        setIsPlaying(false);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setIsSolving(false);
    }
  };

  const traceCount = solveResult?.trace_log.length ?? 0;
  const currentEvent =
    solveResult && traceCursor > 0 && traceCursor <= traceCount
      ? solveResult.trace_log[traceCursor - 1]
      : null;

  const activeScenarioName = customFileName
    ? `${scenarioDetail?.name ?? customFileName} [JSON local]`
    : scenarioDetail?.name ?? selectedScenarioId;

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col bg-[#E8E8E3] text-[#3B443C]">
      <TopBar
        activeView={activeView}
        onSelectView={setActiveView}
        scenarioName={activeScenarioName}
      />

      {activeView === "simulador" && (
        <div className="flex-1 min-h-0 flex flex-row overflow-hidden">
          <ControlPanel
            scenarios={scenarios}
            selectedScenarioId={selectedScenarioId}
            customFileName={customFileName}
            onSelectScenario={handleSelectScenario}
            onUploadJson={handleUploadJson}
            algorithm={algorithm}
            onSelectAlgorithm={setAlgorithm}
            profile={profile}
            onSelectProfile={handleSelectProfile}
            weights={weights}
            onChangeWeight={handleChangeWeight}
            tMax={tMax}
            onChangeTMax={setTMax}
            onExecuteSearch={handleExecuteSearch}
            isSolving={isSolving}
            traceCount={traceCount}
            traceCursor={traceCursor}
            isPlaying={isPlaying}
            speedEps={speedEps}
            onTogglePlay={() => {
              if (!solveResult) return;
              if (traceCursor >= traceCount) {
                setTraceCursor(0);
                setAnimSeconds(0);
              }
              setIsPlaying((p) => !p);
            }}
            onStepBack={() => {
              setIsPlaying(false);
              setTraceCursor((c) => Math.max(0, c - 1));
            }}
            onStepForward={() => {
              setIsPlaying(false);
              setTraceCursor((c) => Math.min(traceCount, c + 1));
            }}
            onJumpEnd={() => {
              setIsPlaying(false);
              setTraceCursor(traceCount);
            }}
            onResetTrace={() => {
              setIsPlaying(false);
              setTraceCursor(0);
              setAnimSeconds(0);
            }}
            onScrubTrace={(idx) => {
              setIsPlaying(false);
              setTraceCursor(idx);
            }}
            onChangeSpeed={setSpeedEps}
            errorMsg={errorMsg}
          />

          <MapCanvas
            scenario={scenarioDetail}
            solveResult={solveResult}
            traceCursor={traceCursor}
            onServedCountChange={setServedCountLive}
          />

          <MetricsPanel
            result={solveResult}
            animSeconds={animSeconds}
            currentEvent={currentEvent}
            servedCountLive={servedCountLive}
            totalRequired={scenarioDetail?.required.length ?? 0}
            tMaxActive={tMax}
          />
        </div>
      )}

      {activeView === "benchmarks" && (
        <div className="flex-1 min-h-0 flex overflow-hidden">
          <BenchmarksView
            scenarioId={selectedScenarioId}
            customScenario={customScenario}
            scenarioLabel={activeScenarioName}
            profile={profile}
            weights={weights}
            tMax={tMax}
          />
        </div>
      )}

      {activeView === "metodologia" && (
        <div className="flex-1 min-h-0 flex overflow-hidden">
          <MethodologyView />
        </div>
      )}
    </div>
  );
}
