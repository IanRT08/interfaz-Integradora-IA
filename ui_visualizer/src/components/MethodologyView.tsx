export function MethodologyView() {
  return (
    <div className="flex-1 h-full overflow-y-auto bg-[#E8E8E3] p-4 flex flex-col gap-4">
      {/* Fila superior: Arquitectura de 3 capas + Estructuras de Datos */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="bg-[#F4F4F0] border border-[#C7AD8D] p-3 flex flex-col gap-2">
          <h2 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#3B443C] border-b border-[#C7AD8D] pb-1.5">
            01 // Arquitectura Desacoplada Motor / E/S / Interfaz
          </h2>
          <div className="font-tech-mono text-[11px] bg-[#E8E8E3] border border-[#C7AD8D] p-2.5 leading-relaxed text-[#3B443C]">
            <div>[Capa 1: io_scenarios]  JSON reproducibles + validación de esquema</div>
            <div className="text-[#6F785B]">        │  Mapping validado (sin importar solver_core)</div>
            <div>[Capa 2: solver_core]   DirectedMultigraph · Floyd-Warshall · h_INEGI</div>
            <div className="text-[#6F785B]">        │  SearchResult + TraceEvent[] (reloj perf_counter_ns)</div>
            <div>[Transporte: api.py]    FastAPI REST (/api/scenarios, /api/solve)</div>
            <div className="text-[#6F785B]">        │  DTO JSON inmutable (cómputo ya concluido en CPU)</div>
            <div>[Capa 3: ui_visualizer] Reproductor discreto SVG + métricas separadas</div>
          </div>
          <ul className="text-[11.5px] text-[#3B443C] list-disc pl-4 flex flex-col gap-1">
            <li>
              <strong>Aislamiento temporal estricto:</strong>{" "}
              <code className="font-tech-mono bg-[#E8E8E3] px-1">t_pre_ms</code> y{" "}
              <code className="font-tech-mono bg-[#E8E8E3] px-1">t_busq_ms</code> se miden en Python con{" "}
              <code className="font-tech-mono bg-[#E8E8E3] px-1">time.perf_counter_ns()</code> sin intervención del DOM; el reloj de animación en pantalla mide únicamente la reproducción visual del{" "}
              <code className="font-tech-mono bg-[#E8E8E3] px-1">trace_log</code>.
            </li>
            <li>
              <strong>Cero sobrecarga en benchmarks:</strong> cuando{" "}
              <code className="font-tech-mono bg-[#E8E8E3] px-1">record_trace=False</code>, el motor no instancia ningún objeto{" "}
              <code className="font-tech-mono bg-[#E8E8E3] px-1">TraceEvent</code>.
            </li>
          </ul>
        </section>

        <section className="bg-[#F4F4F0] border border-[#C7AD8D] p-3 flex flex-col gap-2">
          <h2 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#3B443C] border-b border-[#C7AD8D] pb-1.5">
            02 // Estructuras de Datos Clave
          </h2>
          <table className="w-full border-collapse text-[11px]">
            <thead>
              <tr className="bg-[#3B443C] text-[#E8E8E3]">
                <th className="p-1.5 text-left border border-[#C7AD8D]">Estructura</th>
                <th className="p-1.5 text-left border border-[#C7AD8D]">Representación y Complejidad</th>
              </tr>
            </thead>
            <tbody>
              <tr className="bg-[#F4F4F0]">
                <td className="p-1.5 border border-[#C7AD8D] font-tech-mono font-medium">Estado s</td>
                <td className="p-1.5 border border-[#C7AD8D]">
                  Tupla <span className="font-tech-mono">(v, d_in, M)</span> con{" "}
                  <span className="font-tech-mono">d_in ∈ {"{N,E,S,O,⊥}"}</span> y máscara de bits{" "}
                  <span className="font-tech-mono">M</span> de <span className="font-tech-mono">k</span> bits (
                  <span className="font-tech-mono">1 &lt;&lt; idx</span>), acompañada de{" "}
                  <span className="font-tech-mono">g(s)</span> y reloj operativo <span className="font-tech-mono">τ(s)</span>.
                </td>
              </tr>
              <tr className="bg-[#E8E8E3]">
                <td className="p-1.5 border border-[#C7AD8D] font-tech-mono font-medium">G y G_und</td>
                <td className="p-1.5 border border-[#C7AD8D]">
                  Multigrafo dirigido en listas de adyacencia + matrices <span className="font-tech-mono">D_und</span> (peso lineal{" "}
                  <span className="font-tech-mono">w_d·d + w_r·ρ</span>) y <span className="font-tech-mono">D_fis</span> por Floyd-Warshall{" "}
                  <span className="font-tech-mono">O(|V|³)</span>.
                </td>
              </tr>
              <tr className="bg-[#F4F4F0]">
                <td className="p-1.5 border border-[#C7AD8D] font-tech-mono font-medium">mask_cache[M]</td>
                <td className="p-1.5 border border-[#C7AD8D]">
                  Memoiza por máscara <span className="font-tech-mono">M</span>: <span className="font-tech-mono">h_serv(M)</span>, componentes conexos de{" "}
                  <span className="font-tech-mono">R_pend(M)</span> (Union-Find), <span className="font-tech-mono">MST(T(M))</span> y{" "}
                  <span className="font-tech-mono">MST_fis(T(M))</span> vía Prim, rumbos y fondos de privada pendientes.
                </td>
              </tr>
              <tr className="bg-[#E8E8E3]">
                <td className="p-1.5 border border-[#C7AD8D] font-tech-mono font-medium">OpenDom / ClosedDom</td>
                <td className="p-1.5 border border-[#C7AD8D]">
                  Cubetas hash indexadas por <span className="font-tech-mono">key = 5·v + d_in</span> +{" "}
                  <span className="font-tech-mono">MinHeap</span> con bandera <span className="font-tech-mono">obsolete</span> (eliminación perezosa en{" "}
                  <span className="font-tech-mono">O(1)</span> sin reindexar el montículo).
                </td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>

      {/* Fila inferior: Modelo matemático + Pseudocódigo exacto AStar_INEGI_Dom */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <section className="lg:col-span-5 bg-[#F4F4F0] border border-[#C7AD8D] p-3 flex flex-col gap-2">
          <h2 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#3B443C] border-b border-[#C7AD8D] pb-1.5">
            03 // Formulación Matemática y Heurística Consistente
          </h2>
          <div className="font-tech-mono text-[11px] bg-[#E8E8E3] border border-[#C7AD8D] p-2.5 flex flex-col gap-1.5 text-[#3B443C]">
            <div>
              <span className="font-semibold text-[#A4066A]">Costo de transición:</span>
              <br />
              c(s,e,s&apos;) = w_d·d(e) + w_s·t_serv(e)·I_censar + w_g·φ_giro(d_in,θ(e)) + w_r·ρ(e)
            </div>
            <div>
              <span className="font-semibold text-[#585E30]">Penalización φ_giro:</span>
              <br />
              0.0 (recto o d_in=⊥) | 10.0 (giro 90°) | 25.0 (retorno 180°)
            </div>
            <div>
              <span className="font-semibold text-[#585E30]">Reloj operativo independiente:</span>
              <br />
              Δτ = d(e)/v_cam + t_serv(e)·I_censar + t_cruce(d_in,θ(e)) ≤ T_max
            </div>
            <div>
              <span className="font-semibold text-[#3B443C]">Heurística admisible y consistente:</span>
              <br />
              h_INEGI(s) = h_serv(M) + h_conn(v,M) + h_giros(d_in,M)
              <br />
              • h_serv(M)  = ∑_[e ∈ R\M] (w_d·d(e) + w_r·ρ(e) + w_s·t_serv(e))
              <br />
              • h_conn(v,M)= MST_und(T(M)) + min_[X ∈ T(M)] dist_und(v, X)
              <br />
              • h_giros    = w_g · [25·U + 10·max(0, n_dir − U)]
            </div>
            <div>
              <span className="font-semibold text-[#822B57]">Regla de dominancia parcial en (v, d_in):</span>
              <br />
              s₁ ≼ s₂  ⇔  (M₁ &amp; M₂) == M₂  ∧  g₁ ≤ g₂  ∧  τ₁ ≤ τ₂
            </div>
          </div>
        </section>

        <section className="lg:col-span-7 bg-[#F4F4F0] border border-[#C7AD8D] p-3 flex flex-col gap-2">
          <h2 className="text-[12.5px] font-semibold uppercase tracking-wider text-[#3B443C] border-b border-[#C7AD8D] pb-1.5">
            04 // Pseudocódigo Técnico — AStar_INEGI_Dom
          </h2>
          <pre className="font-tech-mono text-[10.8px] leading-[1.45] bg-[#3B443C] text-[#E8E8E3] p-3 border border-[#C7AD8D] overflow-x-auto">
{`ALGORITHM AStar_INEGI_Dom(G = (V, E, R), weights w, T_max):
  1. D_und, D_fis ← FloydWarshall_Undirected(G, w)          // Preprocesamiento O(|V|³)
  2. s₀ ← (v_dep, d_in = ⊥, M = 0, g = 0, τ = 0)
  3. (h₀, τ_lb₀) ← Evaluate_h_INEGI(s₀, mask_cache)
  4. IF h₀ = ∞ OR τ_lb₀ > T_max THEN RETURN SIN_SOLUCION
  5. MinHeap.push((f = h₀, h₀, s₀));  OpenDom[v_dep, ⊥].insert(s₀)
  6. WHILE MinHeap ≠ ∅ DO:
  7.   s ← MinHeap.pop_min()
  8.   IF s.obsolete THEN CONTINUE                          // Eliminación perezosa O(1)
  9.   Move s from OpenDom[s.v, s.d_in] to ClosedDom[s.v, s.d_in]
 10.   IF s.M == FULL_MASK AND s.v == v_dep THEN RETURN Reconstruct(s)
 11.   FOR EACH transitable arc e = (s.v → u) ∈ Out(s.v) DO:
 12.     censar ← (e.mask_bit ≠ 0) AND ((s.M & e.mask_bit) == 0)
 13.     M' ← s.M | e.mask_bit IF censar ELSE s.M
 14.     g' ← s.g + StepCost(w, e, censar, s.d_in)
 15.     τ' ← s.τ + StepTime(v_cam, t_cruce, e, censar, s.d_in)
 16.     IF ∃ o ∈ ClosedDom[u, e.θ] ∪ OpenDom[u, e.θ] :
              (o.M & M') == M' AND o.g ≤ g' AND o.τ ≤ τ' THEN
 17.       n_dom ← n_dom + 1;  CONTINUE                     // Poda por dominancia
 18.     (h', τ_lb_rest) ← Evaluate_h_INEGI((u, e.θ, M'), mask_cache)
 19.     IF τ' + τ_lb_rest > T_max THEN
 20.       n_tim ← n_tim + 1;  CONTINUE                     // Poda temprana temporal
 21.     FOR EACH o ∈ OpenDom[u, e.θ] WITH (M' & o.M) == o.M AND g' ≤ o.g AND τ' ≤ o.τ:
 22.       o.obsolete ← True;  Remove o from OpenDom[u, e.θ];  n_dom ← n_dom + 1
 23.     Create s' = (u, e.θ, M', g', τ', h');  OpenDom[u, e.θ].insert(s')
 24.     MinHeap.push((g' + h', h', s'))
 25. RETURN SIN_SOLUCION`}
          </pre>
        </section>
      </div>
    </div>
  );
}
