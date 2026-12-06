import sys
from functools import lru_cache
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from io_scenarios import load_scenario  # noqa: E402
from solver_core import DirectedMultigraph, SearchProblem  # noqa: E402


@lru_cache(maxsize=None)
def _scenario(name: str) -> dict:
    return load_scenario(name)


@lru_cache(maxsize=None)
def _graph(name: str) -> DirectedMultigraph:
    return DirectedMultigraph.from_dict(_scenario(name))


@lru_cache(maxsize=None)
def _problem(name: str, profile: str) -> SearchProblem:
    return SearchProblem(_graph(name), profile)


@lru_cache(maxsize=None)
def _solve(name: str, profile: str, algorithm: str):
    from solver_core import solve

    return solve(_problem(name, profile), algorithm, timeout_s=120)


@pytest.fixture
def scenario():
    return _scenario


@pytest.fixture
def graph():
    return _graph


@pytest.fixture
def problem():
    return _problem


@pytest.fixture
def solved():
    return _solve
