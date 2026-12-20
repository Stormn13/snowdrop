import random

from brute import brute_decomposition_counts
from engine.decomposition import decomposition_analysis
from engine.model import build_forbidden
from engine.solver import solve_matching


def _random_forbidden(subs, rng, density=0.25):
    forbidden = set()
    for u in subs:
        for v in subs:
            if u != v and rng.random() < density:
                forbidden.add((u, v))
    return forbidden


def test_unique_matching_has_every_edge_forced():
    subs = ["a", "b", "c", "d"]
    cycle = {"a": "b", "b": "c", "c": "d", "d": "a"}
    keep = set(cycle.items())
    forbidden = {
        (u, v) for u in subs for v in subs if u != v and (u, v) not in keep
    }
    result = decomposition_analysis(subs, forbidden, cycle)
    assert result["forced_pair_count"] == 4
    assert result["dead_edge_count"] == 0
    assert result["decomposition_mode"] == "EXACT"


def test_complete_graph_has_no_forced_pairs_and_no_dead_edges():
    subs = ["a", "b", "c", "d"]
    cycle = {"a": "b", "b": "c", "c": "d", "d": "a"}
    result = decomposition_analysis(subs, set(), cycle)
    assert result["forced_pair_count"] == 0
    assert result["dead_edge_count"] == 0


def test_decomposition_matches_brute_force_random_graphs():
    rng = random.Random(77)
    for _ in range(40):
        n = rng.randint(3, 6)
        subs = [f"m{i}" for i in range(n)]
        forbidden = _random_forbidden(subs, rng, density=rng.choice([0.15, 0.3, 0.45]))
        brute = brute_decomposition_counts(subs, forbidden)
        if brute is None:
            result = decomposition_analysis(subs, forbidden, None)
            assert result["decomposition_mode"] == "NOT_APPLICABLE"
            continue
        solved = solve_matching(subs, forbidden, seed=rng.randint(0, 1000))
        assert solved.status == "FOUND"
        result = decomposition_analysis(subs, forbidden, solved.matching)
        assert (result["forced_pair_count"], result["dead_edge_count"]) == brute


def test_two_cycle_mode_label_and_infeasible_shape():
    subs = ["a", "b", "c", "d"]
    cycle = {"a": "b", "b": "c", "c": "d", "d": "a"}
    result = decomposition_analysis(subs, set(), cycle, ban_two_cycles=True)
    assert result["decomposition_mode"] == "UNCONSTRAINED_2CYCLES"
    assert result["forced_pair_count"] == 0

    infeasible = decomposition_analysis(["a", "b"], {("a", "b"), ("b", "a")}, None)
    assert infeasible == {
        "forced_pair_count": 0,
        "dead_edge_count": 0,
        "decomposition_mode": "NOT_APPLICABLE",
    }


def test_history_forbidden_participates_in_decomposition():
    subs = ["a", "b", "c", "d"]
    history = [
        (2024, "a", "b"), (2024, "b", "c"), (2024, "c", "d"), (2024, "d", "a")
    ]
    forbidden = build_forbidden(subs, history_pairs=history, excluded_years=[2024])
    solved = solve_matching(subs, forbidden, seed=1)
    assert solved.status == "FOUND"
    result = decomposition_analysis(subs, forbidden, solved.matching)
    brute = brute_decomposition_counts(subs, forbidden)
    assert (result["forced_pair_count"], result["dead_edge_count"]) == brute
