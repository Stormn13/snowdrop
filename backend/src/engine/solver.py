from __future__ import annotations

import random
from typing import Iterable

from .model import (
    InvalidMatchingError,
    SolverResult,
    admissible_adjacency,
    validate_matching,
)

DEFAULT_NODE_BUDGET = 200_000


def _randomized_kuhn_perfect(
    subs: list[str], adj: dict[str, list[str]], rng: random.Random
) -> dict[str, str] | None:
    """Randomized augmenting-path perfect matching (O(n * |E|))."""
    order = list(subs)
    rng.shuffle(order)
    neighbors = {g: list(adj[g]) for g in subs}
    for g in subs:
        rng.shuffle(neighbors[g])

    match_r: dict[str, str] = {}

    def dfs(g: str, seen: set[str]) -> bool:
        for r in neighbors[g]:
            if r in seen:
                continue
            seen.add(r)
            current = match_r.get(r)
            if current is None or dfs(current, seen):
                match_r[r] = g
                return True
        return False

    for g in order:
        if not dfs(g, set()):
            return None
    return {g: r for r, g in match_r.items()}


def _kuhn_max_matching(subs: list[str], adj: dict[str, list[str]]) -> dict[str, str]:
    """Deterministic maximum bipartite matching (giver -> receiver)."""
    match_r: dict[str, str] = {}

    def dfs(g: str, seen: set[str]) -> bool:
        for r in adj[g]:
            if r in seen:
                continue
            seen.add(r)
            current = match_r.get(r)
            if current is None or dfs(current, seen):
                match_r[r] = g
                return True
        return False

    for g in subs:
        dfs(g, set())
    return {g: r for r, g in match_r.items()}


def _two_switch_refine(
    subs: list[str],
    adj_sets: dict[str, set[str]],
    matching: dict[str, str],
    rng: random.Random,
    attempts: int | None = None,
) -> None:
    n = len(subs)
    if n < 2:
        return
    total = attempts if attempts is not None else 16 * n
    for _ in range(total):
        u1, u2 = rng.sample(subs, 2)
        v1, v2 = matching[u1], matching[u2]
        if v2 in adj_sets[u1] and v1 in adj_sets[u2]:
            matching[u1], matching[u2] = v2, v1


def find_two_cycle_free_matching(
    subs: list[str],
    adj: dict[str, list[str]],
    rng: random.Random,
    node_budget: int = DEFAULT_NODE_BUDGET,
) -> tuple[dict[str, str] | None, bool]:
    """Bounded randomized MRV backtracking avoiding 2-cycles.

    Returns (matching_or_None, budget_exceeded). If budget_exceeded is False
    and matching is None, the search space was exhausted (proven infeasible).
    """
    n = len(subs)
    if n == 0:
        return {}, False
    assignment: dict[str, str] = {}
    used: set[str] = set()
    nodes = 0
    exceeded = False

    def rec(remaining: int) -> bool:
        nonlocal nodes, exceeded
        if remaining == 0:
            return True
        nodes += 1
        if nodes > node_budget:
            exceeded = True
            return False

        best_g: str | None = None
        best_opts: list[str] = []
        for g in subs:
            if g in assignment:
                continue
            opts = [v for v in adj[g] if v not in used and assignment.get(v) != g]
            if best_g is None or len(opts) < len(best_opts) or (
                len(opts) == len(best_opts) and rng.random() < 0.5
            ):
                best_g = g
                best_opts = opts
                if not opts:
                    break
        if best_g is None or not best_opts:
            return False

        rng.shuffle(best_opts)
        for v in best_opts:
            assignment[best_g] = v
            used.add(v)
            if rec(remaining - 1):
                return True
            used.remove(v)
            del assignment[best_g]
            if exceeded:
                return False
        return False

    if rec(n):
        return dict(assignment), False
    return None, exceeded


def solve_matching(
    subs: Iterable[str],
    forbidden: Iterable[tuple[str, str]],
    ban_two_cycles: bool = False,
    seed: int | None = None,
    node_budget: int = DEFAULT_NODE_BUDGET,
) -> SolverResult:
    """Find one valid draw (bijection, no self-loops/forbidden edges).

    When ban_two_cycles is enabled, uses randomized MRV backtracking with a
    bounded node budget. Exhausting the budget yields SEARCH_LIMIT (never a
    false INFEASIBLE).
    """
    subs_list = list(dict.fromkeys(subs))
    rng = random.Random(seed)
    adj = admissible_adjacency(subs_list, forbidden)
    adj_sets = {g: set(rs) for g, rs in adj.items()}

    # A perfect matching ignoring 2-cycles is a fast necessary condition.
    base_match = _randomized_kuhn_perfect(subs_list, adj, rng)
    if base_match is None:
        return SolverResult("INFEASIBLE", None)

    if not ban_two_cycles:
        matching = dict(base_match)
        _two_switch_refine(subs_list, adj_sets, matching, rng)
        try:
            validate_matching(subs_list, forbidden, matching, ban_two_cycles=False)
        except InvalidMatchingError:
            matching = dict(base_match)
        return SolverResult("FOUND", matching)

    found, exceeded = find_two_cycle_free_matching(
        subs_list, adj, rng, node_budget=node_budget
    )
    if found is not None:
        try:
            validate_matching(subs_list, forbidden, found, ban_two_cycles=True)
        except InvalidMatchingError:
            return SolverResult("SEARCH_LIMIT", None)
        return SolverResult("FOUND", found)
    if exceeded:
        return SolverResult("SEARCH_LIMIT", None)
    return SolverResult("INFEASIBLE", None)
