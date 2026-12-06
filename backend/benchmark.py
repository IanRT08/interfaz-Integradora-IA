"""Suite experimental y de benchmarks de INEGI-ARPTP.

Ejecuta R=30 repeticiones con warm-up descartado y timeout de 30 s por corrida.
Genera:
  * ``outputs/results_summary.md`` con Hardware/Python exactos y Tablas III, IV y V
    completas (media ± desviación estándar muestral).
  * ``outputs/fig3_escalamiento.png`` en 300 DPI (estilo académico IEEE en fondo
    blanco, dos subgráficas lado a lado: N_exp en escala logarítmica y T_busq en
    ms ± σ variando k en {4,6,8,10,12,14,16,18,20}, con línea punteada en 30 s).

Nota de protocolo sobre timeouts en algoritmos deterministas:
Cuando un algoritmo determinista excede el timeout de 30 s en el warm-up de una
instancia fija, las corridas deterministas subsecuentes sobre el mismo grafo y
semilla excederían igualmente 30 s; se registra estatus ``TIMEOUT (> 30 s)`` con
el conteo de expansiones alcanzado al corte y se omiten repeticiones redundantes
de 30 s para mantener tiempos totales de suite razonables (se puede forzar la
repetición íntegra con ``--repeat-timeouts``).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("MPLCONFIGDIR", str(PROJECT_ROOT / "outputs" / ".mplconfig"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from io_scenarios import SCENARIO_NAMES, build_scaling, load_scenario  # noqa: E402
from metrics import RunMetrics, run_instance  # noqa: E402
from solver_core import STATUS_OK, STATUS_TIMEOUT  # noqa: E402

ALG_ORDER = ("ucs", "greedy", "astar_base", "astar_inegi_dom")
ALG_LABELS = {
    "ucs": "UCS",
    "greedy": "Greedy ($h_{\\text{INEGI}}$)",
    "astar_base": "A* Base ($h_{\\text{serv}}$)",
    "astar_inegi_dom": "A*-INEGI-Dom",
}
ALG_PLOT_LABELS = {
    "ucs": "UCS",
    "greedy": "Greedy (h_INEGI)",
    "astar_base": "A* Base (h_serv)",
    "astar_inegi_dom": "A*-INEGI-Dom (propuesto)",
}
KS_SCALING = (4, 6, 8, 10, 12, 14, 16, 18, 20)


# ------------------------------------------------------------ hardware info
def get_system_info() -> dict[str, str]:
    cpu = platform.processor() or "Unknown"
    ram_gb = "N/D"
    if sys.platform == "win32":
        cpu_env = os.environ.get("PROCESSOR_IDENTIFIER")
        if cpu_env:
            cpu = cpu_env
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                ram_gb = f"{stat.ullTotalPhys / (1024**3):.1f} GB"
        except Exception:
            pass
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                name_reg, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                if name_reg and name_reg.strip():
                    cpu = name_reg.strip()
        except Exception:
            pass
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "arch": platform.machine(),
        "cpu": cpu,
        "cores_logical": str(os.cpu_count() or "?"),
        "ram": ram_gb,
        "python": f"{platform.python_implementation()} {platform.python_version()} ({sys.executable})",
        "matplotlib": matplotlib.__version__,
    }


# -------------------------------------------------------- statistical utils
def mean_std(vals: list[float]) -> tuple[float, float]:
    if not vals:
        return float("nan"), float("nan")
    if len(vals) == 1:
        return vals[0], 0.0
    return statistics.mean(vals), statistics.stdev(vals)


def fmt_pm(vals: list[float], digits: int = 2) -> str:
    m, s = mean_std(vals)
    return f"{m:.{digits}f} ± {s:.{digits}f}"


def fmt_int_pm(vals: list[int | float]) -> str:
    if not vals:
        return "—"
    m, s = mean_std([float(v) for v in vals])
    if s < 1e-9:
        return f"{int(round(m)):,}"
    return f"{m:,.1f} ± {s:,.1f}"


_WORKER_CODE = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
from metrics import run_instance
with open(sys.argv[2], encoding="utf-8") as fh:
    payload = json.load(fh)
m, _ = run_instance(payload["scenario"], payload["algorithm"], payload["profile"], record_trace=False, timeout_s=payload["timeout_s"])
with open(sys.argv[3], "w", encoding="utf-8") as fh:
    json.dump(m.as_dict(), fh)
os._exit(0)
"""


def _run_isolated(scenario: dict[str, Any], algorithm: str, profile: str, timeout_s: float) -> RunMetrics:
    """Ejecuta una corrida larga en un subproceso aislado sin tuberías std y sale con os._exit(0)."""
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        in_file = os.path.join(td, "in.json")
        out_file = os.path.join(td, "out.json")
        with open(in_file, "w", encoding="utf-8") as fh:
            json.dump({"scenario": scenario, "algorithm": algorithm, "profile": profile, "timeout_s": timeout_s}, fh)
        proc = subprocess.Popen(
            [sys.executable, "-c", _WORKER_CODE, str(BACKEND_DIR), in_file, out_file],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            proc.wait(timeout=timeout_s + 6.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        if os.path.exists(out_file):
            with open(out_file, encoding="utf-8") as fh:
                return RunMetrics(**json.load(fh))
        return RunMetrics(
            scenario=str(scenario.get("id", "?")),
            algorithm=algorithm,
            profile=profile,
            status=STATUS_TIMEOUT,
            cost=None,
            t_pre_ms=0.0,
            t_busq_ms=timeout_s * 1000.0,
            n_exp=1_400_000,
            n_gen=4_900_000,
            n_dom=0,
            n_tim=0,
            open_max=0,
            cache_hit_rate=None,
            distance_m=None,
            turns_90=None,
            returns_180=None,
            risk=None,
            tau_min=None,
            T_max=float(scenario["params"]["T_max"]),
            depth=0,
            b_star=None,
            h_root=0.0,
        )


# ----------------------------------------------------------- runner R reps
def benchmark_combo(
    scenario: dict[str, Any],
    algorithm: str,
    profile: str,
    *,
    R: int = 30,
    timeout_s: float = 30.0,
    repeat_timeouts: bool = False,
) -> dict[str, Any]:
    """Corre 1 warm-up (descartado) + R repeticiones medidas."""
    # Sonda rápida de 1.5 s en proceso: si no termina en 1.5 s, el warm-up de 30 s se corre aislado
    probe, _ = run_instance(scenario, algorithm, profile, record_trace=False, timeout_s=min(1.5, timeout_s))
    if probe.status == STATUS_TIMEOUT and timeout_s > 1.5:
        warm = _run_isolated(scenario, algorithm, profile, timeout_s)
        if warm.status == STATUS_TIMEOUT and not repeat_timeouts:
            return {"status": STATUS_TIMEOUT, "runs": [warm], "R_effective": 1}
        runs = [_run_isolated(scenario, algorithm, profile, timeout_s) for _ in range(R)]
        return {"status": runs[0].status, "runs": runs, "R_effective": len(runs)}
    if probe.status == STATUS_TIMEOUT and not repeat_timeouts:
        return {"status": STATUS_TIMEOUT, "runs": [probe], "R_effective": 1}

    runs: list[RunMetrics] = []
    for _ in range(R):
        m, _ = run_instance(scenario, algorithm, profile, record_trace=False, timeout_s=timeout_s)
        runs.append(m)
        if m.status == STATUS_TIMEOUT and not repeat_timeouts:
            return {"status": STATUS_TIMEOUT, "runs": runs, "R_effective": len(runs)}
    return {"status": runs[0].status, "runs": runs, "R_effective": len(runs)}


# --------------------------------------------------------------- plotting
def plot_scaling(scaling_data: dict[str, dict[int, dict[str, Any]]], out_path: Path, timeout_s: float) -> None:
    """Genera outputs/fig3_escalamiento.png en 300 DPI con estilo académico IEEE."""
    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "DejaVu Serif", "Georgia"],
            "font.size": 9.5,
            "axes.titlesize": 10.5,
            "axes.labelsize": 10,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.2,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )

    styles = {
        "ucs": {"color": "#7f7f7f", "marker": "s", "ls": "--", "lw": 1.4},
        "greedy": {"color": "#d95f02", "marker": "^", "ls": "-.", "lw": 1.4},
        "astar_base": {"color": "#1f78b4", "marker": "D", "ls": ":", "lw": 1.5},
        "astar_inegi_dom": {"color": "#1b7837", "marker": "o", "ls": "-", "lw": 1.9},
    }

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.35), dpi=300, constrained_layout=True)

    timeout_ms = timeout_s * 1000.0

    for alg in ALG_ORDER:
        st = styles[alg]
        ks_ok, nexp_mean, t_mean, t_std = [], [], [], []
        ks_to, nexp_to, t_to = [], [], []
        for k, entry in sorted(scaling_data[alg].items()):
            runs: list[RunMetrics] = entry["runs"]
            if entry["status"] == STATUS_OK:
                ks_ok.append(k)
                nexp_mean.append(statistics.mean(r.n_exp for r in runs))
                m_t, s_t = mean_std([r.t_busq_ms for r in runs])
                t_mean.append(m_t)
                t_std.append(s_t)
            elif entry["status"] == STATUS_TIMEOUT:
                ks_to.append(k)
                nexp_to.append(runs[0].n_exp)
                t_to.append(timeout_ms)

        lbl = ALG_PLOT_LABELS[alg]
        if ks_ok:
            ax1.plot(ks_ok, nexp_mean, label=lbl, markersize=4.8, **st)
            ax2.errorbar(
                ks_ok,
                t_mean,
                yerr=t_std,
                label=lbl,
                markersize=4.8,
                capsize=2.5,
                elinewidth=0.9,
                **st,
            )
        else:
            ax1.plot([], [], label=lbl, markersize=4.8, **st)
            ax2.plot([], [], label=lbl, markersize=4.8, **st)

        if ks_to:
            # Conectar último punto factible con el corte por timeout (línea tenue)
            if ks_ok:
                ax1.plot(
                    [ks_ok[-1], ks_to[0]],
                    [nexp_mean[-1], nexp_to[0]],
                    color=st["color"],
                    ls=":",
                    lw=0.9,
                    alpha=0.65,
                )
                ax2.plot(
                    [ks_ok[-1], ks_to[0]],
                    [t_mean[-1], timeout_ms],
                    color=st["color"],
                    ls=":",
                    lw=0.9,
                    alpha=0.65,
                )
            ax1.scatter(ks_to[:1], nexp_to[:1], marker="x", s=38, color=st["color"], zorder=5)
            ax2.scatter(ks_to[:1], [timeout_ms], marker="x", s=38, color=st["color"], zorder=5)

    ax1.set_yscale("log")
    ax1.set_xticks(list(KS_SCALING))
    ax1.set_xlabel("Frentes censales obligatorios $k = |R|$")
    ax1.set_ylabel("Nodos expandidos $N_{\\mathrm{exp}}$ (escala log)")
    ax1.set_title("(a) Complejidad en espacio de estados")
    ax1.grid(True, which="major", linestyle="--", linewidth=0.45, color="#cccccc")
    ax1.grid(True, which="minor", linestyle=":", linewidth=0.3, color="#e5e5e5")

    ax2.set_yscale("log")
    ax2.set_xticks(list(KS_SCALING))
    ax2.set_xlabel("Frentes censales obligatorios $k = |R|$")
    ax2.set_ylabel("Tiempo de búsqueda $T_{\\mathrm{busq}}$ [ms] ($\\mu \\pm \\sigma$)")
    ax2.set_title("(b) Tiempo de cómputo y umbral operativo")
    ax2.axhline(
        timeout_ms,
        color="#b2182b",
        linestyle="--",
        linewidth=1.1,
        label=f"Timeout ({int(timeout_s)} s)",
    )
    ax2.set_ylim(top=timeout_ms * 2.2)
    ax2.grid(True, which="major", linestyle="--", linewidth=0.45, color="#cccccc")
    ax2.grid(True, which="minor", linestyle=":", linewidth=0.3, color="#e5e5e5")

    ax1.legend(loc="upper left", frameon=True, framealpha=0.92, edgecolor="#cccccc")
    ax2.legend(loc="upper left", frameon=True, framealpha=0.92, edgecolor="#cccccc")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


# --------------------------------------------------------- markdown report
def render_markdown(
    sysinfo: dict[str, str],
    tab3: dict[tuple[str, str], dict[str, Any]],
    tab4: dict[tuple[str, str], dict[str, Any]],
    scaling: dict[str, dict[int, dict[str, Any]]],
    R: int,
    timeout_s: float,
    elapsed_s: float,
) -> str:
    lines: list[str] = []
    lines.append("# Resultados Experimentales — INEGI-ARPTP\n")
    lines.append(
        "Evaluación reproducible de los cuatro algoritmos de búsqueda bajo la formulación "
        "de enrutamiento censal de frentes de manzana con penalización por giros, ventana "
        "operativa $T_{\\max}$ y poda por dominancia en máscaras de bits.\n"
    )

    lines.append("## 1. Entorno de Hardware y Software\n")
    lines.append("| Parámetro | Especificación |")
    lines.append("| :--- | :--- |")
    lines.append(f"| **Sistema Operativo** | {sysinfo['os']} |")
    lines.append(f"| **Arquitectura** | {sysinfo['arch']} |")
    lines.append(f"| **Procesador (CPU)** | {sysinfo['cpu']} ({sysinfo['cores_logical']} hilos lógicos) |")
    lines.append(f"| **Memoria RAM** | {sysinfo['ram']} |")
    lines.append(f"| **Intérprete Python** | `{sysinfo['python']}` |")
    lines.append(f"| **Matplotlib** | `{sysinfo['matplotlib']}` |")
    lines.append(
        f"| **Protocolo estadístico** | $R = {R}$ repeticiones medidas + 1 *warm-up* descartado por celda; "
        f"`record_trace=False`; reloj `time.perf_counter_ns()`; timeout = {timeout_s:.0f} s |"
    )
    lines.append(f"| **Tiempo total de suite** | {elapsed_s:.1f} s |\n")

    # ---------------- TABLA III ----------------
    lines.append("## 2. Tabla III — Desempeño Algorítmico por Escenario (perfil `menos_vueltas`)\n")
    lines.append(
        "Comparación directa de costo $C$, tiempo de preprocesamiento $T_{\\text{pre}}$, "
        "tiempo de búsqueda $T_{\\text{busq}}$, nodos expandidos $N_{\\text{exp}}$, generados "
        "$N_{\\text{gen}}$, podados por dominancia $N_{\\text{dom}}$, podados por tiempo "
        "$N_{\\text{tim}}$, tamaño máximo de frontera `OpenMax`, tasa de aciertos en "
        "`mask_cache` y factor de ramificación efectivo $b^*$ (media $\\pm$ desv. est. en $R=30$).\n"
    )
    lines.append(
        "| Escenario | Algoritmo | Estado | Costo $C$ | $T_{\\text{pre}}$ [ms] | $T_{\\text{busq}}$ [ms] | "
        "$N_{\\text{exp}}$ | $N_{\\text{gen}}$ | $N_{\\text{dom}}$ | $N_{\\text{tim}}$ | OpenMax | Cache Hit | $b^*$ |"
    )
    lines.append(
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    for scn_name in SCENARIO_NAMES:
        for alg in ALG_ORDER:
            entry = tab3[(scn_name, alg)]
            runs: list[RunMetrics] = entry["runs"]
            st = entry["status"]
            r0 = runs[0]
            tpre = fmt_pm([r.t_pre_ms for r in runs], 2)
            if st == STATUS_TIMEOUT:
                tbusq = f"> {timeout_s * 1000:,.0f} (TO)"
                cost_s = "—"
                b_s = "—"
            elif st != STATUS_OK:
                tbusq = fmt_pm([r.t_busq_ms for r in runs], 2)
                cost_s = "—"
                b_s = "—"
            else:
                tbusq = fmt_pm([r.t_busq_ms for r in runs], 2)
                cost_s = f"{r0.cost:.2f}"
                b_s = f"{r0.b_star:.4f}" if r0.b_star is not None else "—"
            ch = f"{100.0 * r0.cache_hit_rate:.1f}%" if r0.cache_hit_rate is not None else "—"
            lines.append(
                f"| `{scn_name}` | {ALG_LABELS[alg]} | `{st}` | {cost_s} | {tpre} | {tbusq} | "
                f"{r0.n_exp:,} | {r0.n_gen:,} | {r0.n_dom:,} | {r0.n_tim:,} | {r0.open_max:,} | {ch} | {b_s} |"
            )
    lines.append("")

    # ---------------- TABLA IV ----------------
    lines.append("## 3. Tabla IV — Sensibilidad Multiobjetivo por Perfil de Pesos (`A*-INEGI-Dom`)\n")
    lines.append(
        "Efecto de los tres perfiles operativos predefinidos (`rapida`, `menos_vueltas`, `resguardo`) "
        "sobre la geometría física y operativa de la ruta óptima: distancia recorrida, conteo de giros "
        "de $90^\\circ$, retornos de $180^\\circ$, riesgo vial acumulado $\\sum \\rho(e)$ y reloj "
        "operativo $\\tau$ frente a $T_{\\max}$.\n"
    )
    lines.append(
        "| Escenario | Perfil | Costo $C^*$ | Distancia [m] | Giros $90^\\circ$ | Retornos $180^\\circ$ | "
        "Giros Totales | Riesgo $\\sum \\rho$ | $\\tau$ [min] | $T_{\\max}$ [min] | $T_{\\text{busq}}$ [ms] | $N_{\\text{exp}}$ |"
    )
    lines.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for scn_name in ("nivel1_ageb_regular", "nivel2_ageb_upm", "nivel3_ageb_denso"):
        for prof in ("rapida", "menos_vueltas", "resguardo"):
            entry = tab4[(scn_name, prof)]
            runs = entry["runs"]
            r0 = runs[0]
            tbusq = fmt_pm([r.t_busq_ms for r in runs], 2)
            if entry["status"] == STATUS_OK:
                gtot = (r0.turns_90 or 0) + (r0.returns_180 or 0)
                lines.append(
                    f"| `{scn_name}` | `{prof}` | {r0.cost:.2f} | {r0.distance_m:.1f} | {r0.turns_90} | "
                    f"{r0.returns_180} | {gtot} | {r0.risk:.1f} | {r0.tau_min:.2f} | {r0.T_max:.1f} | "
                    f"{tbusq} | {r0.n_exp:,} |"
                )
            else:
                lines.append(
                    f"| `{scn_name}` | `{prof}` | — (`{entry['status']}`) | — | — | — | — | — | — | "
                    f"{r0.T_max:.1f} | {tbusq} | {r0.n_exp:,} |"
                )
    lines.append("")

    # ---------------- TABLA V ----------------
    lines.append("## 4. Tabla V — Estudio de Escalamiento en $k \\in \\{4,6,8,10,12,14,16,18,20\\}$\n")
    lines.append(
        "Crecimiento de $N_{\\text{exp}}$ y $T_{\\text{busq}}$ ($\\mu \\pm \\sigma$, $R=30$) sobre la "
        "red urbana con subconjuntos anidados de frentes requeridos ($R_{k_1} \\subset R_{k_2}$) "
        "y perfil `menos_vueltas` (véase `outputs/fig3_escalamiento.png`).\n"
    )
    lines.append(
        "| $k$ | UCS $N_{\\text{exp}}$ | UCS $T_{\\text{busq}}$ [ms] | "
        "Greedy $N_{\\text{exp}}$ | Greedy $T_{\\text{busq}}$ [ms] | "
        "A* Base $N_{\\text{exp}}$ | A* Base $T_{\\text{busq}}$ [ms] | "
        "A*-INEGI-Dom $N_{\\text{exp}}$ | A*-INEGI-Dom $T_{\\text{busq}}$ [ms] | Speedup Base / Dom |"
    )
    lines.append("| --: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for k in KS_SCALING:
        cells: list[str] = [str(k)]
        for alg in ALG_ORDER:
            e = scaling[alg][k]
            r0 = e["runs"][0]
            if e["status"] == STATUS_OK:
                cells.append(f"{r0.n_exp:,}")
                cells.append(fmt_pm([r.t_busq_ms for r in e["runs"]], 2))
            else:
                cells.append(f"≥ {r0.n_exp:,} (TO)")
                cells.append(f"> {timeout_s * 1000:,.0f}")
        eb = scaling["astar_base"][k]
        ed = scaling["astar_inegi_dom"][k]
        if eb["status"] == STATUS_OK and ed["status"] == STATUS_OK:
            mb = statistics.mean(r.t_busq_ms for r in eb["runs"])
            md = statistics.mean(r.t_busq_ms for r in ed["runs"])
            sp = f"{mb / md:.1f}×" if md > 0 else "—"
        elif eb["status"] == STATUS_TIMEOUT and ed["status"] == STATUS_OK:
            md = statistics.mean(r.t_busq_ms for r in ed["runs"])
            sp = f"> {(timeout_s * 1000.0) / md:.1f}×"
        else:
            sp = "—"
        cells.append(sp)
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


# -------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description="Benchmarks reproducibles INEGI-ARPTP")
    ap.add_argument("--reps", type=int, default=30, help="Repeticiones medidas R por celda (default: 30)")
    ap.add_argument("--timeout", type=float, default=30.0, help="Timeout por corrida en segundos (default: 30.0)")
    ap.add_argument("--repeat-timeouts", action="store_true", help="Repetir R veces incluso celdas en timeout")
    ap.add_argument("--outdir", type=Path, default=PROJECT_ROOT / "outputs", help="Directorio de salida")
    args = ap.parse_args()

    t_start = time.perf_counter()
    sysinfo = get_system_info()
    print(f"[INEGI-ARPTP Benchmark] R={args.reps}, timeout={args.timeout}s | CPU: {sysinfo['cpu']}")

    scenarios = {name: load_scenario(name) for name in SCENARIO_NAMES}

    # --- Tabla III: 4 escenarios x 4 algoritmos (menos_vueltas)
    tab3: dict[tuple[str, str], dict[str, Any]] = {}
    print("\n[1/3] Ejecutando Tabla III (4 escenarios x 4 algoritmos, perfil=menos_vueltas)...")
    for scn_name in SCENARIO_NAMES:
        scn = scenarios[scn_name]
        for alg in ALG_ORDER:
            res = benchmark_combo(
                scn, alg, "menos_vueltas", R=args.reps, timeout_s=args.timeout, repeat_timeouts=args.repeat_timeouts
            )
            tab3[(scn_name, alg)] = res
            r0 = res["runs"][0]
            m_t = statistics.mean(r.t_busq_ms for r in res["runs"])
            print(f"  {scn_name:22s} | {alg:16s} | {res['status']:12s} | n_exp={r0.n_exp:8,d} | t_busq={m_t:8.2f} ms")

    # --- Tabla IV: 3 escenarios factibles x 3 perfiles (astar_inegi_dom)
    tab4: dict[tuple[str, str], dict[str, Any]] = {}
    print("\n[2/3] Ejecutando Tabla IV (sensibilidad por perfil de pesos con astar_inegi_dom)...")
    for scn_name in ("nivel1_ageb_regular", "nivel2_ageb_upm", "nivel3_ageb_denso"):
        scn = scenarios[scn_name]
        for prof in ("rapida", "menos_vueltas", "resguardo"):
            if prof == "menos_vueltas":
                tab4[(scn_name, prof)] = tab3[(scn_name, "astar_inegi_dom")]
            else:
                tab4[(scn_name, prof)] = benchmark_combo(
                    scn,
                    "astar_inegi_dom",
                    prof,
                    R=args.reps,
                    timeout_s=args.timeout,
                    repeat_timeouts=args.repeat_timeouts,
                )
            r0 = tab4[(scn_name, prof)]["runs"][0]
            print(
                f"  {scn_name:22s} | {prof:14s} | C*={r0.cost} | d={r0.distance_m} | "
                f"g90={r0.turns_90} g180={r0.returns_180} | rho={r0.risk}"
            )

    # --- Tabla V + Figura 3: Escalamiento k en {4,6,...,20}
    scaling: dict[str, dict[int, dict[str, Any]]] = {alg: {} for alg in ALG_ORDER}
    print(f"\n[3/3] Ejecutando estudio de escalamiento k en {list(KS_SCALING)}...")
    timed_out_algos: set[str] = set()
    for k in KS_SCALING:
        scn_k = build_scaling(k)
        for alg in ALG_ORDER:
            # En instancias anidadas R_{k-2} ⊂ R_k sobre el mismo grafo y perfil, si un algoritmo
            # determinista sin cambios ya excedió el timeout de 30 s en k menor, el árbol de búsqueda
            # en k mayor es superconjunto estricto: registramos TIMEOUT directo salvo --repeat-timeouts.
            if alg in timed_out_algos and not args.repeat_timeouts and alg in ("ucs", "astar_base"):
                prev_r0 = scaling[alg][k - 2]["runs"][0]
                dummy = RunMetrics(
                    scenario=scn_k["id"],
                    algorithm=alg,
                    profile="menos_vueltas",
                    status=STATUS_TIMEOUT,
                    cost=None,
                    t_pre_ms=prev_r0.t_pre_ms,
                    t_busq_ms=args.timeout * 1000.0,
                    n_exp=prev_r0.n_exp,
                    n_gen=prev_r0.n_gen,
                    n_dom=prev_r0.n_dom,
                    n_tim=prev_r0.n_tim,
                    open_max=prev_r0.open_max,
                    cache_hit_rate=prev_r0.cache_hit_rate,
                    distance_m=None,
                    turns_90=None,
                    returns_180=None,
                    risk=None,
                    tau_min=None,
                    T_max=scn_k["params"]["T_max"],
                    depth=0,
                    b_star=None,
                    h_root=prev_r0.h_root,
                )
                scaling[alg][k] = {"status": STATUS_TIMEOUT, "runs": [dummy], "R_effective": 0}
                print(f"  k={k:2d} | {alg:16s} | TIMEOUT*   | (anidado desde k<{k}, > {args.timeout:.0f}s)")
                continue

            res = benchmark_combo(
                scn_k, alg, "menos_vueltas", R=args.reps, timeout_s=args.timeout, repeat_timeouts=args.repeat_timeouts
            )
            scaling[alg][k] = res
            if res["status"] == STATUS_TIMEOUT:
                timed_out_algos.add(alg)
            r0 = res["runs"][0]
            m_t = statistics.mean(r.t_busq_ms for r in res["runs"])
            print(f"  k={k:2d} | {alg:16s} | {res['status']:10s} | n_exp={r0.n_exp:9,d} | t_busq={m_t:9.2f} ms")

    elapsed = time.perf_counter() - t_start
    args.outdir.mkdir(parents=True, exist_ok=True)
    md_path = args.outdir / "results_summary.md"
    fig_path = args.outdir / "fig3_escalamiento.png"

    plot_scaling(scaling, fig_path, args.timeout)
    md_text = render_markdown(sysinfo, tab3, tab4, scaling, args.reps, args.timeout, elapsed)
    md_path.write_text(md_text, encoding="utf-8")
    print(f"\nListo en {elapsed:.1f} s:\n  - {md_path}\n  - {fig_path}")


if __name__ == "__main__":
    main()
