import random

from brute import brute_permanent, valid_matchings
from engine.model import admissible_matrix, build_forbidden
from engine.ryser import (
    count_two_cycle_free_exact,
    count_valid_draws,
    permanent_ryser,
)


def test_derangement_counts_via_ryser():
    derangements = {2: 1, 3: 2, 4: 9, 5: 44, 6: 265, 7: 1854}
    for n, expected in derangements.items():
        matrix = [[0 if i == j else 1 for j in range(n)] for i in range(n)]
        assert permanent_ryser(matrix) == expected
        assert brute_permanent(matrix) == expected


def test_random_matrices_match_brute_force():
    rng = random.Random(1234)
    for _ in range(40):
        n = rng.randint(1, 6)
        matrix = [[rng.randint(0, 1) for _ in range(n)] for _ in range(n)]
        assert permanent_ryser(matrix) == brute_permanent(matrix)


def test_count_modes_and_structural_fallback():
    subs = [f"m{i}" for i in range(15)]
    outcome = count_valid_draws(subs, set(), ban_two_cycles=False)
    assert outcome.count is None
    assert outcome.count_mode == "STRUCTURAL_FALLBACK"
    assert outcome.upper_bound is False

    banned = count_valid_draws(subs, set(), ban_two_cycles=True)
    assert banned.count is None
    assert banned.count_mode == "STRUCTURAL_FALLBACK"


def test_two_cycle_exact_count_matches_brute_force():
    for n in (3, 4, 5):
        subs = [f"m{i}" for i in range(n)]
        forbidden = build_forbidden(subs)
        expected = len(valid_matchings(subs, forbidden, ban_two_cycles=True))
        outcome = count_valid_draws(subs, forbidden, ban_two_cycles=True)
        assert outcome.count_mode == "EXACT_BACKTRACK_2CYCLE"
        assert outcome.upper_bound is False
        assert outcome.count == expected


def test_two_cycle_upper_bound_for_larger_n():
    subs = [f"m{i}" for i in range(9)]
    outcome = count_valid_draws(subs, set(), ban_two_cycles=True)
    assert outcome.count_mode == "UPPER_BOUND_RYSER_2CYCLE"
    assert outcome.upper_bound is True
    # Ryser counts derangements (including 2-cycles), so it is an upper bound.
    exact_free = len(valid_matchings(subs, set(), ban_two_cycles=True))
    assert outcome.count is not None
    assert exact_free <= outcome.count
    assert outcome.count == 133496  # !9


def test_exact_constrained_count_reports_incomplete_when_budget_exhausted():
    subs = ["a", "b", "c", "d", "e"]
    forbidden = build_forbidden(subs)
    from engine.model import admissible_adjacency

    adj = admissible_adjacency(subs, forbidden)
    count, completed = count_two_cycle_free_exact(subs, adj, node_budget=0)
    assert count is None
    assert completed is False


def test_ryser_respects_forbidden_exclusions():
    subs = ["a", "b", "c", "d"]
    forbidden = {("a", "b")}
    matrix = admissible_matrix(subs, forbidden)
    expected = len(valid_matchings(subs, forbidden, ban_two_cycles=False))
    assert permanent_ryser(matrix) == expected == 6  # !4=9 minus 3 matchings using a->b
