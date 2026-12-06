export type ViewTab = "simulador" | "benchmarks" | "metodologia";

export type AlgorithmId = "ucs" | "greedy" | "astar_base" | "astar_inegi_dom";
export type ProfileId = "rapida" | "menos_vueltas" | "resguardo";

export interface WeightsConfig {
  w_d: number;
  w_s: number;
  w_g: number;
  w_r: number;
  name?: string;
}

export interface ScenarioSummary {
  id: string;
  name: string;
  level: number;
  description: string;
  T_max: number;
  depot: number | string;
  k: number;
  n_vertices: number;
  n_arcs: number;
  meta: Record<string, unknown>;
}

export interface VertexDTO {
  id: number | string;
  x: number;
  y: number;
  kind: string;
}

export interface ArcDTO {
  id: number | string;
  u: number | string;
  v: number | string;
  d: number;
  theta: "N" | "S" | "E" | "O";
  rho: number;
  t_serv: number;
  transitable: boolean;
  kind: string;
  street?: number;
  label?: string | null;
}

export interface UrbanBlockDTO {
  id: string;
  row: number;
  col: number;
  x: number;
  y: number;
  width: number;
  height: number;
  is_upm: boolean;
}

export interface ScenarioDetail {
  schema_version?: number;
  id: string;
  name: string;
  level: number;
  description: string;
  seed: number;
  params: {
    v_cam: number;
    t_cruce: { recto: number; giro90: number; retorno180: number };
    return_to_depot: boolean;
    T_max: number;
    depot: number | string;
  };
  vertices: VertexDTO[];
  arcs: ArcDTO[];
  required: Array<number | string>;
  blocked_streets?: number[];
  meta?: Record<string, unknown>;
  blocks: UrbanBlockDTO[];
}

export type TraceEventKind =
  | "push_open"
  | "pop_expand"
  | "prune_dominance"
  | "prune_time"
  | "goal_found";

export interface TraceEventDTO {
  kind: TraceEventKind;
  node_id: number;
  parent_id: number;
  v: number | string;
  d_in: string;
  arc: number | string | null;
  f: number | null;
  g: number;
  h: number | null;
  tau: number;
  M: number;
}

export interface RouteStepDTO {
  step: number;
  arc_id: number | string;
  u: number | string;
  v: number | string;
  censar: boolean;
  label: string | null;
  d: number;
}

export interface SolveMetricsDTO {
  t_pre_ms: number;
  t_busq_ms: number;
  cost: number | null;
  depth: number;
  n_exp: number;
  n_gen: number;
  n_dom: number;
  n_tim: number;
  n_inf: number;
  open_max: number;
  cache_hit_rate: number | null;
  b_star: number | null;
  h_root: number | null;
  distance_m: number | null;
  turns_90: number | null;
  returns_180: number | null;
  risk: number | null;
  tau_min: number | null;
  T_max: number;
  k_total: number;
  k_served: number;
}

export interface SolveResponseDTO {
  algorithm: AlgorithmId;
  profile: string;
  weights: WeightsConfig;
  status: "SOLUCION" | "SIN_SOLUCION" | "TIMEOUT";
  optimal: boolean;
  reason: string | null;
  metrics: SolveMetricsDTO;
  arc_ids: Array<number | string>;
  route_steps: RouteStepDTO[];
  trace_log: TraceEventDTO[];
  trace_total_count: number;
  trace_truncated: boolean;
}

export interface CompareRowDTO {
  algorithm: AlgorithmId;
  status: "SOLUCION" | "SIN_SOLUCION" | "TIMEOUT";
  optimal: boolean;
  reason: string | null;
  metrics: SolveMetricsDTO;
}

export interface CompareResponseDTO {
  scenario_id: string;
  profile: string;
  T_max: number;
  results: CompareRowDTO[];
}

export interface BenchmarkSectionDTO {
  title: string;
  description: string;
  headers: string[];
  rows: string[][];
}

export interface BenchmarksPayloadDTO {
  available: boolean;
  has_figure: boolean;
  figure_url?: string;
  sections: BenchmarkSectionDTO[];
  raw_markdown?: string;
}
