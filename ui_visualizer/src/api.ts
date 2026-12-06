import {
  AlgorithmId,
  BenchmarksPayloadDTO,
  CompareResponseDTO,
  ProfileId,
  ScenarioDetail,
  ScenarioSummary,
  SolveResponseDTO,
  WeightsConfig,
} from "./types";

const API_BASE = "";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      if (err?.detail) detail = String(err.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function fetchCatalog(): Promise<{
  scenarios: ScenarioSummary[];
  profiles: Record<ProfileId, WeightsConfig>;
  algorithms: AlgorithmId[];
}> {
  return requestJson("/api/scenarios");
}

export async function fetchScenario(id: string): Promise<ScenarioDetail> {
  return requestJson(`/api/scenarios/${encodeURIComponent(id)}`);
}

export async function validateCustomScenario(raw: unknown): Promise<ScenarioDetail> {
  return requestJson("/api/validate", {
    method: "POST",
    body: JSON.stringify(raw),
  });
}

export async function executeSolve(params: {
  scenarioId?: string;
  scenarioData?: ScenarioDetail | null;
  algorithm: AlgorithmId;
  profile: ProfileId;
  weights: WeightsConfig;
  T_max: number;
  recordTrace?: boolean;
}): Promise<SolveResponseDTO> {
  return requestJson("/api/solve", {
    method: "POST",
    body: JSON.stringify({
      scenario_id: params.scenarioData ? null : params.scenarioId,
      scenario_data: params.scenarioData ?? null,
      algorithm: params.algorithm,
      profile: params.profile,
      weights: params.weights,
      T_max: params.T_max,
      record_trace: params.recordTrace ?? true,
      timeout_s: 20.0,
    }),
  });
}

export async function executeCompare(params: {
  scenarioId?: string;
  scenarioData?: ScenarioDetail | null;
  profile: ProfileId;
  weights: WeightsConfig;
  T_max: number;
}): Promise<CompareResponseDTO> {
  return requestJson("/api/compare", {
    method: "POST",
    body: JSON.stringify({
      scenario_id: params.scenarioData ? null : params.scenarioId,
      scenario_data: params.scenarioData ?? null,
      profile: params.profile,
      weights: params.weights,
      T_max: params.T_max,
      timeout_s: 12.0,
    }),
  });
}

export async function fetchBenchmarks(): Promise<BenchmarksPayloadDTO> {
  return requestJson("/api/benchmarks");
}
