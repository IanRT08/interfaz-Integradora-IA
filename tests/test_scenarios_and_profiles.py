"""Infactibilidad, perfiles de peso, trazas y métricas."""
import pytest

from io_scenarios import SCENARIO_NAMES, list_scenarios, load_scenario
from metrics import effective_branching_factor, route_statistics, run_instance
from solver_core import ALGORITHMS, STATUS_NONE, STATUS_OK, SearchProblem, solve


@pytest.mark.parametrize("alg", list(ALGORITHMS))
@pytest.mark.parametrize("profile", ["rapida", "menos_vueltas", "resguardo"])
def test_control_infactible_returns_sin_solucion(alg, profile, problem):
    p = problem("control_infactible", profile)
    r = solve(p, alg, timeout_s=15.0)
    assert r.status == STATUS_NONE
    assert r.cost is None
    assert r.path == []


def test_nivel2_menos_vueltas_fewer_turns_than_rapida(solved, graph):
    """En nivel2, menos_vueltas produce estrictamente menos giros que rapida (>= distancia)."""
    g = graph("nivel2_ageb_upm")
    r_rap = solved("nivel2_ageb_upm", "rapida", "astar_inegi_dom")
    r_mv = solved("nivel2_ageb_upm", "menos_vueltas", "astar_inegi_dom")
    assert r_rap.status == STATUS_OK and r_mv.status == STATUS_OK

    st_rap = route_statistics(g, r_rap.path, "rapida")
    st_mv = route_statistics(g, r_mv.path, "menos_vueltas")

    assert st_mv["turns_total"] < st_rap["turns_total"], (
        f"Se esperaban menos giros en menos_vueltas ({st_mv['turns_total']}) "
        f"que en rapida ({st_rap['turns_total']})"
    )
    assert st_mv["distance_m"] >= st_rap["distance_m"] - 1e-6


def test_record_trace_flag_strict_behavior(problem):
    p = problem("nivel1_ageb_regular", "menos_vueltas")
    r_no = solve(p, "astar_inegi_dom", record_trace=False)
    assert r_no.trace is None

    r_yes = solve(p, "astar_inegi_dom", record_trace=True)
    assert isinstance(r_yes.trace, list) and len(r_yes.trace) > 0
    kinds = {ev.kind for ev in r_yes.trace}
    assert {"push_open", "pop_expand", "goal_found"}.issubset(kinds)
    assert r_yes.trace[-1].kind == "goal_found"
    assert abs(r_yes.cost - r_no.cost) <= 1e-9


def test_effective_branching_factor_bisection():
    # Para b=2, d=4: sum_{i=0..4} 2^i = 31 => N_exp = 30
    b = effective_branching_factor(30, 4, tol=1e-6)
    assert b is not None
    assert abs(b - 2.0) <= 1e-5
    # Verificar ecuación polinómica general
    n_exp, d = 252, 24
    b2 = effective_branching_factor(n_exp, d, tol=1e-6)
    poly = sum(b2**i for i in range(d + 1))
    assert abs(poly - (n_exp + 1)) <= 1e-3


def test_all_four_scenarios_present_and_valid():
    present = set(list_scenarios())
    assert set(SCENARIO_NAMES) == present
    s1 = load_scenario("nivel1_ageb_regular")
    s2 = load_scenario("nivel2_ageb_upm")
    s3 = load_scenario("nivel3_ageb_denso")
    sc = load_scenario("control_infactible")

    assert 16 <= s1["meta"]["n_vertices"] <= 20 and s1["meta"]["k"] == 5 and s1["meta"]["n_blocked_streets"] == 0
    assert 30 <= s2["meta"]["n_vertices"] <= 36 and s2["meta"]["k"] == 10 and s2["meta"]["n_privadas"] == 2 and s2["meta"]["n_blocked_streets"] == 2
    assert 48 <= s3["meta"]["n_vertices"] <= 64 and s3["meta"]["k"] == 15 and s3["meta"]["n_privadas"] == 3 and s3["meta"]["n_blocked_streets"] == 4
    assert sc["meta"]["k"] >= 1


def test_metrics_runner_separates_times():
    scn = load_scenario("nivel1_ageb_regular")
    m, r = run_instance(scn, "astar_inegi_dom", "menos_vueltas")
    assert m.status == STATUS_OK
    assert m.t_pre_ms > 0.0 and m.t_busq_ms > 0.0
    assert m.b_star is not None and m.b_star >= 1.0
    assert m.cache_hit_rate is not None and 0.0 <= m.cache_hit_rate <= 1.0
