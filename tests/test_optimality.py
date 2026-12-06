"""Optimalidad: UCS, A* base y A*-INEGI-Dom deben coincidir en C*."""
import pytest

from metrics import route_statistics
from solver_core import STATUS_OK

TOL = 1e-6
OPTIMAL_ALGOS = ("ucs", "astar_base", "astar_inegi_dom")


@pytest.mark.parametrize("name", ["nivel1_ageb_regular", "nivel2_ageb_upm"])
def test_same_optimal_cost_menos_vueltas(name, solved):
    results = {a: solved(name, "menos_vueltas", a) for a in OPTIMAL_ALGOS}
    for a, r in results.items():
        assert r.status == STATUS_OK, (a, r.status)
        assert r.optimal
    c_ref = results["ucs"].cost
    for a, r in results.items():
        assert abs(r.cost - c_ref) <= TOL, f"{a}: {r.cost} != UCS {c_ref}"


@pytest.mark.parametrize("profile", ["rapida", "menos_vueltas", "resguardo"])
def test_same_optimal_cost_all_profiles_nivel1(profile, solved):
    costs = [solved("nivel1_ageb_regular", profile, a).cost for a in OPTIMAL_ALGOS]
    assert max(costs) - min(costs) <= TOL


@pytest.mark.parametrize("name", ["nivel1_ageb_regular", "nivel2_ageb_upm", "nivel3_ageb_denso"])
@pytest.mark.parametrize("profile", ["rapida", "menos_vueltas", "resguardo"])
def test_route_is_valid_and_cost_recomputes(name, profile, solved, graph):
    r = solved(name, profile, "astar_inegi_dom")
    assert r.status == STATUS_OK
    g = graph(name)
    st = route_statistics(g, r.path, profile)
    assert st["all_served"] and st["ends_at_depot"]
    assert abs(st["cost"] - r.cost) <= TOL
    assert abs(st["tau_min"] - r.tau) <= TOL
    assert r.tau <= g.T_max + 1e-9


@pytest.mark.parametrize("name", ["nivel1_ageb_regular", "nivel2_ageb_upm"])
def test_greedy_feasible_but_not_better(name, solved):
    opt = solved(name, "menos_vueltas", "astar_inegi_dom")
    gr = solved(name, "menos_vueltas", "greedy")
    assert gr.status == STATUS_OK
    assert not gr.optimal
    assert gr.cost >= opt.cost - TOL


def test_dominance_reduces_search(solved):
    base = solved("nivel2_ageb_upm", "menos_vueltas", "astar_base")
    dom = solved("nivel2_ageb_upm", "menos_vueltas", "astar_inegi_dom")
    ucs = solved("nivel2_ageb_upm", "menos_vueltas", "ucs")
    assert dom.n_exp < base.n_exp < ucs.n_exp
    assert dom.n_dom > 0
