"""Consistencia empírica y estructural de h_INEGI y tau_lb_rest."""
import pytest

from solver_core import BOT, STATUS_OK, astar_inegi_dom
from solver_core.model import step_cost, step_time

EPS = 1e-9


@pytest.mark.parametrize("name", ["nivel1_ageb_regular", "nivel2_ageb_upm", "nivel3_ageb_denso"])
@pytest.mark.parametrize("profile", ["rapida", "menos_vueltas", "resguardo"])
def test_heuristic_consistency_on_explored_transitions(name, profile, problem):
    """Verifica h(s) - h(s') <= c(s,a,s') + 1e-9 en todas las transiciones exploradas."""
    p = problem(name, profile)
    r = astar_inegi_dom(p, record_trace=True, timeout_s=30.0)
    assert r.status == STATUS_OK
    assert r.trace is not None

    G = p.graph
    H = p.heuristic
    w = p.weights

    # Meta tiene h=0 y tau_lb_rest=0
    for d in range(5):
        hg, tbg = H.evaluate(G.depot, d, G.full_mask)
        assert abs(hg) <= EPS
        assert abs(tbg) <= EPS

    # Verificar sobre cada nodo expandido y todos sus sucesores transitables
    expanded = [ev for ev in r.trace if ev.kind == "pop_expand"]
    assert len(expanded) > 0

    from solver_core.model import DIR_INDEX

    for ev in expanded:
        v = ev.v
        d_in = BOT if ev.d_in == "BOT" else DIR_INDEX[ev.d_in]
        M = ev.M
        h_s, tlb_s = H.evaluate(v, d_in, M)
        assert abs(h_s - ev.h) <= EPS

        for ai in G.out_arcs[v]:
            a = G.arcs[ai]
            censar = bool(a.mask_bit) and not (M & a.mask_bit)
            M2 = (M | a.mask_bit) if censar else M
            c = step_cost(w, a.d, a.t_serv, censar, d_in, a.theta, a.rho)
            dt = step_time(G.v_cam, G.crossing, a.d, a.t_serv, censar, d_in, a.theta)
            h_sp, tlb_sp = H.evaluate(a.v, a.theta, M2)

            assert h_s - h_sp <= c + EPS, (
                f"Violación de consistencia en {name}/{profile}: "
                f"s=({v},{ev.d_in},{bin(M)}) -> s'=({a.v},{a.theta},{bin(M2)}): "
                f"h(s)={h_s}, h(s')={h_sp}, c={c}"
            )
            assert tlb_s - tlb_sp <= dt + EPS, (
                f"Violación de consistencia temporal en {name}/{profile}: "
                f"tlb(s)={tlb_s}, tlb(s')={tlb_sp}, dt={dt}"
            )


def test_heuristic_breakdown_sum_and_cache(problem):
    p = problem("nivel2_ageb_upm", "menos_vueltas")
    p.reset()
    H = p.heuristic
    bd = H.breakdown(p.graph.depot, BOT, 0)
    assert abs(bd.h - (bd.h_serv + bd.h_conn + bd.h_giros)) <= EPS
    assert abs(bd.h_serv - H.h_serv(0)) <= EPS
    assert abs(bd.h_conn - H.h_conn(p.graph.depot, 0)) <= EPS
    assert abs(bd.h_giros - H.h_giros(BOT, 0, v=p.graph.depot)) <= EPS
    assert abs(bd.tau_lb_rest - H.tau_lb_rest(p.graph.depot, BOT, 0)) <= EPS
    assert H.cache_hit_rate > 0.0
