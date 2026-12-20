import random

import pytest

from engine.model import (
    InvalidMatchingError,
    build_forbidden,
    validate_matching,
)
from engine.solver import solve_matching


def _complete_forbidden(subs, keep):
    keep_set = set(keep)
    return {
        (u, v)
        for u in subs
        for v in subs
        if u != v and (u, v) not in keep_set
    }


def test_basic_matching_is_valid_bijection():
    subs = ["a", "b", "c", "d", "e"]
    result = solve_matching(subs, set(), seed=1)
    assert result.status == "FOUND"
    validate_matching(subs, set(), result.matching)
    assert set(result.matching) == set(subs)
    assert set(result.matching.values()) == set(subs)
    assert all(g != r for g, r in result.matching.items())


def test_forbidden_edges_are_respected():
    subs = ["a", "b", "c", "d"]
    forced_cycle = [("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")]
    forbidden = _complete_forbidden(subs, forced_cycle)
    result = solve_matching(subs, forbidden, seed=3)
    assert result.status == "FOUND"
    assert result.matching == dict(forced_cycle)
    validate_matching(subs, forbidden, result.matching)


def test_impossible_when_no_perfect_matching():
    subs = ["a", "b", "c"]
    forbidden = {("a", "b"), ("a", "c")}
    result = solve_matching(subs, forbidden, seed=0)
    assert result.status == "INFEASIBLE"
    assert result.matching is None


def test_history_merge_ignores_departed_members_and_other_years():
    subs = ["a", "b", "c"]
    history = [
        (2024, "a", "c"),
        (2024, "x", "a"),
        (2024, "a", "x"),
        (2025, "a", "b"),
    ]
    forbidden = build_forbidden(
        subs,
        manual_exclusions=[("a", "b")],
        history_pairs=history,
        excluded_years=[2024],
    )
    assert ("a", "b") in forbidden  # manual
    assert ("a", "c") in forbidden  # 2024 history
    assert ("a", "x") not in forbidden  # departed member ignored
    assert ("x", "a") not in forbidden
    # 2025 not selected, but manual already covers a->b
    forbidden_2025 = build_forbidden(subs, (), history, [2025])
    assert ("a", "b") in forbidden_2025
    assert ("a", "c") not in forbidden_2025


def test_two_members_require_mutual_swap_so_ban_two_cycles_is_infeasible():
    subs = ["a", "b"]
    allowed = solve_matching(subs, set(), ban_two_cycles=False, seed=0)
    assert allowed.status == "FOUND"
    assert allowed.matching == {"a": "b", "b": "a"}

    banned = solve_matching(subs, set(), ban_two_cycles=True, seed=0)
    assert banned.status == "INFEASIBLE"
    assert banned.matching is None


def test_three_member_cycle_is_two_cycle_free():
    subs = ["a", "b", "c"]
    result = solve_matching(subs, set(), ban_two_cycles=True, seed=2)
    assert result.status == "FOUND"
    validate_matching(subs, set(), result.matching, ban_two_cycles=True)


def test_two_cycle_ban_exhaustive_infeasible_on_paired_blocks():
    subs = ["a", "b", "c", "d"]
    keep = [("a", "b"), ("b", "a"), ("c", "d"), ("d", "c")]
    forbidden = _complete_forbidden(subs, keep)
    without_ban = solve_matching(subs, forbidden, ban_two_cycles=False, seed=0)
    assert without_ban.status == "FOUND"
    with_ban = solve_matching(subs, forbidden, ban_two_cycles=True, seed=0)
    assert with_ban.status == "INFEASIBLE"


def test_four_member_two_cycle_free_draw_found():
    subs = ["a", "b", "c", "d"]
    result = solve_matching(subs, set(), ban_two_cycles=True, seed=7)
    assert result.status == "FOUND"
    validate_matching(subs, set(), result.matching, ban_two_cycles=True)


def test_two_cycle_search_limit_is_honest():
    subs = [f"m{i}" for i in range(14)]
    forbidden = set()
    result = solve_matching(
        subs, forbidden, ban_two_cycles=True, seed=11, node_budget=0
    )
    assert result.status == "SEARCH_LIMIT"
    assert result.matching is None


def test_deterministic_with_seed():
    subs = ["a", "b", "c", "d", "e", "f"]
    forbidden = {("a", "b"), ("c", "d")}
    r1 = solve_matching(subs, forbidden, seed=42)
    r2 = solve_matching(subs, forbidden, seed=42)
    assert r1.status == "FOUND" and r2.status == "FOUND"
    assert r1.matching == r2.matching


def test_validate_matching_rejects_violations():
    subs = ["a", "b", "c"]
    with pytest.raises(InvalidMatchingError):
        validate_matching(subs, set(), {"a": "a", "b": "c", "c": "b"})
    with pytest.raises(InvalidMatchingError):
        validate_matching(subs, {("a", "b")}, {"a": "b", "b": "c", "c": "a"})
    with pytest.raises(InvalidMatchingError):
        validate_matching(subs, set(), {"a": "b", "b": "b", "c": "c"})
    with pytest.raises(InvalidMatchingError):
        validate_matching(
            ["a", "b"], set(), {"a": "b", "b": "a"}, ban_two_cycles=True
        )
