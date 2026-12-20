import random

from brute import brute_decomposition_counts, valid_matchings
from engine.feasibility import compute_analysis, hall_bottleneck
from engine.model import build_forbidden
from engine.solver import solve_matching


def test_hall_bottleneck_returns_blind_counts():
    subs = ["a", "b", "c", "d"]
    forbidden = {
        ("a", "b"), ("a", "d"),
        ("b", "a"), ("b", "d"),
    }
    bottleneck = hall_bottleneck(subs, forbidden)
    assert bottleneck is not None
    assert bottleneck.violating_givers == 2
    assert bottleneck.available_recipients == 1
    assert "2 givers share only 1 allowed recipient" == bottleneck.message


def test_hall_bottleneck_singular_giver_and_plural_recipients():
    subs = ["a", "b", "c"]
    forbidden = {("a", "b"), ("a", "c")}
    bottleneck = hall_bottleneck(subs, forbidden)
    assert bottleneck is not None
    assert bottleneck.violating_givers == 1
    assert bottleneck.available_recipients == 0
    assert "1 giver shares only 0 allowed recipients" == bottleneck.message


def test_hall_bottleneck_singular_giver_and_singular_recipient():
    subs = ["a", "b", "c", "d"]
    forbidden = {
        ("a", "b"), ("a", "c"),
        ("b", "a"), ("b", "c"),
        ("c", "a"), ("c", "b"),
    }
    bottleneck = hall_bottleneck(subs, forbidden)
    assert bottleneck is not None
    assert bottleneck.violating_givers == 3
    assert bottleneck.available_recipients == 1
    assert "3 givers share only 1 allowed recipient" == bottleneck.message


def test_analysis_exact_modes_and_rule_damage():
    subs = ["a", "b", "c"]
    analysis = compute_analysis(subs)
    assert analysis["feasible"] is True
    assert analysis["count_mode"] == "EXACT_RYSER"
    assert analysis["valid_draw_count"] == 2
    assert analysis["upper_bound"] is False
    assert analysis["ranking_mode"] == "EXACT"
    assert analysis["rule_damage_mode"] == "EXACT"
    assert analysis["rule_damage"] == []

    with_rule = compute_analysis(subs, manual_exclusions=[("a", "b")])
    assert with_rule["valid_draw_count"] == 1
    assert with_rule["rule_damage"] == [
        {"kind": "EXCLUSION", "from_sub": "a", "to_sub": "b", "lost_draws": 1}
    ]
    candidates = {(c["from_sub"], c["to_sub"]): c["lost_draws"] for c in with_rule["candidate_rules"]}
    assert candidates[("a", "c")] == 1
    assert ("a", "b") not in candidates


def test_year_toggle_rule_damage_and_history_merge():
    subs = ["a", "b", "c", "d"]
    history = [
        (2024, "a", "b"), (2024, "b", "a"), (2024, "c", "d"), (2024, "d", "c"),
        (2025, "a", "c"), (2025, "b", "d"), (2025, "c", "a"), (2025, "d", "b"),
    ]
    base = compute_analysis(subs, history_pairs=history, excluded_years=[])
    assert base["valid_draw_count"] == 9  # !4
    with_2024 = compute_analysis(subs, history_pairs=history, excluded_years=[2024])
    forbidden_2024 = build_forbidden(subs, history_pairs=history, excluded_years=[2024])
    expected = len(valid_matchings(subs, forbidden_2024))
    assert with_2024["valid_draw_count"] == expected
    year_rule = [r for r in with_2024["rule_damage"] if r["kind"] == "YEAR"]
    assert len(year_rule) == 1
    assert year_rule[0]["year"] == 2024
    assert year_rule[0]["lost_draws"] == 9 - expected


def test_impossible_analysis_reports_bottleneck_and_restorations():
    subs = ["a", "b", "c"]
    manual = [("a", "b"), ("a", "c")]
    analysis = compute_analysis(subs, manual_exclusions=manual)
    assert analysis["feasible"] is False
    assert analysis["valid_draw_count"] == 0
    assert analysis["bottleneck"] is not None
    assert analysis["bottleneck"]["violating_givers"] == 1
    assert analysis["bottleneck"]["available_recipients"] == 0
    restorable = analysis["restorable_by"]
    assert len(restorable) == 2
    assert all(r["valid_draw_count"] == 1 for r in restorable)


def test_restorable_rules_ranked_by_remaining_draw_count():
    subs = ["a", "b", "c", "d"]
    # a must give b/c/d; all forbidden -> impossible. The extra b->a rule reduces
    # the count restored by re-adding a->b.
    manual = [("a", "b"), ("a", "c"), ("a", "d"), ("b", "a")]
    analysis = compute_analysis(subs, manual_exclusions=manual)
    assert analysis["feasible"] is False
    restorable = analysis["restorable_by"]
    assert restorable
    counts = [r["valid_draw_count"] for r in restorable]
    assert counts == sorted(counts, reverse=True)
    best = restorable[0]
    assert best["kind"] == "EXCLUSION"
    # Sanity check against a direct count of the best restored graph.
    manual_wo = [p for p in manual if p != (best["from_sub"], best["to_sub"])]
    forbidden_wo = build_forbidden(subs, manual_wo)
    assert best["valid_draw_count"] == len(valid_matchings(subs, forbidden_wo))


def test_two_member_two_cycle_ban_is_infeasible_without_hall_counts():
    subs = ["a", "b"]
    analysis = compute_analysis(subs, ban_two_cycles=True)
    assert analysis["feasible"] is False
    assert analysis["count_mode"] == "EXACT_BACKTRACK_2CYCLE"
    assert analysis["valid_draw_count"] == 0
    assert analysis["bottleneck"]["violating_givers"] is None
    assert "mutual swap" in analysis["bottleneck"]["message"]


def test_ban_two_cycles_upper_bound_modes_for_larger_n():
    subs = [f"m{i}" for i in range(9)]
    analysis = compute_analysis(subs, ban_two_cycles=True, seed=5)
    assert analysis["feasible"] is True
    assert analysis["count_mode"] == "UPPER_BOUND_RYSER_2CYCLE"
    assert analysis["upper_bound"] is True
    assert analysis["valid_draw_count"] == 133496
    assert analysis["ranking_mode"] == "UPPER_BOUND"
    assert analysis["rule_damage_mode"] == "UPPER_BOUND"


def test_structural_fallback_above_fourteen():
    subs = [f"m{i}" for i in range(15)]
    analysis = compute_analysis(subs, ban_two_cycles=False, seed=5)
    assert analysis["feasible"] is True
    assert analysis["count_mode"] == "STRUCTURAL_FALLBACK"
    assert analysis["valid_draw_count"] is None
    assert analysis["ranking_mode"] == "STRUCTURAL"
    assert analysis["rule_damage_mode"] == "STRUCTURAL"
    assert len(analysis["candidate_rules"]) == 10
    assert all(c["lost_draws"] is None for c in analysis["candidate_rules"])


def test_decomposition_counts_in_analysis_match_brute_force():
    rng = random.Random(31)
    for _ in range(25):
        n = rng.randint(3, 6)
        subs = [f"m{i}" for i in range(n)]
        manual = []
        for u in subs:
            for v in subs:
                if u != v and rng.random() < 0.2:
                    manual.append((u, v))
        analysis = compute_analysis(subs, manual_exclusions=manual)
        forbidden = build_forbidden(subs, manual)
        brute = brute_decomposition_counts(subs, forbidden)
        exact = len(valid_matchings(subs, forbidden))
        assert analysis["valid_draw_count"] == exact
        if brute is None:
            assert analysis["feasible"] is False
        else:
            assert analysis["feasible"] is True
            assert (
                analysis["forced_pair_count"],
                analysis["dead_edge_count"],
            ) == brute


def test_analysis_never_returns_member_pair_identities():
    subs = ["a", "b", "c", "d", "e", "f"]
    analysis = compute_analysis(subs, manual_exclusions=[("a", "b")], seed=2)
    # Only rule refs (input rules/candidates) may contain subs; no chosen pairs.
    serialized = repr(analysis)
    assert "receiver" not in serialized
    assert "receiver_sub" not in serialized
    assert "matching" not in serialized
