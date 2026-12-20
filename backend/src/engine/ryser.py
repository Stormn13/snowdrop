from __future__ import annotations

from .model import (
    CountOutcome,
    admissible_adjacency,
    admissible_matrix,
)

EXACT_RYSER_MAX_N = 14
EXACT_CONSTRAINED_MAX_N = 8
CONSTRAINED_NODE_BUDGET = 200_000


def permanent_ryser(matrix: list[list[int]]) -> int:
    """Exact matrix permanent via Ryser's formula in Gray-code order.

    Complexity O(n * 2^n). Used for counting valid draws for n <= 14.
    """
    n = len(matrix)
    if n == 0:
        return 1
    row_sums = [0] * n
    total = 0
    prev_gray = 0
    for k in range(1, 1 << n):
        gray = k ^ (k >> 1)
        diff = gray ^ prev_gray
        col = (diff & -diff).bit_length() - 1
        if gray & diff:
            for i in range(n):
                row_sums[i] += matrix[i][col]
        else:
            for i in range(n):
                row_sums[i] -= matrix[i][col]
        prev_gray = gray
        prod = 1
        for s in row_sums:
            if s == 0:
                prod = 0
                break
            prod *= s
        if gray.bit_count() & 1:
            total -= prod
        else:
            total += prod
    if n & 1:
        total = -total
    return total


def count_two_cycle_free_exact(
    subs: list[str],
    adj: dict[str, list[str]],
    node_budget: int = CONSTRAINED_NODE_BUDGET,
) -> tuple[int | None, bool]:
    """Backtracking count of bijections with no allowed 2-cycles.

    Returns (count, completed). completed is False when the node budget was
    exceeded before exhausting the search space.
    """
    n = len(subs)
    if n == 0:
        return 1, True
    order = sorted(subs, key=lambda g: (len(adj[g]), g))
    assignment: dict[str, str] = {}
    used: set[str] = set()
    nodes = 0
    count = 0
    exceeded = False

    def rec(idx: int) -> None:
        nonlocal nodes, count, exceeded
        if exceeded:
            return
        if idx == n:
            count += 1
            return
        nodes += 1
        if nodes > node_budget:
            exceeded = True
            return
        g = order[idx]
        for v in adj[g]:
            if v in used or assignment.get(v) == g:
                continue
            assignment[g] = v
            used.add(v)
            rec(idx + 1)
            used.remove(v)
            del assignment[g]
            if exceeded:
                return

    rec(0)
    if exceeded:
        return None, False
    return count, True


def count_valid_draws(
    subs: list[str],
    forbidden: set[tuple[str, str]],
    ban_two_cycles: bool = False,
    ryser_max_n: int = EXACT_RYSER_MAX_N,
    exact_constrained_max_n: int = EXACT_CONSTRAINED_MAX_N,
    constrained_node_budget: int = CONSTRAINED_NODE_BUDGET,
) -> CountOutcome:
    n = len(subs)
    if not ban_two_cycles:
        if n <= ryser_max_n:
            matrix = admissible_matrix(subs, forbidden)
            return CountOutcome(permanent_ryser(matrix), "EXACT_RYSER", False)
        return CountOutcome(None, "STRUCTURAL_FALLBACK", False)

    if n <= exact_constrained_max_n:
        adj = admissible_adjacency(subs, forbidden)
        count, completed = count_two_cycle_free_exact(
            subs, adj, node_budget=constrained_node_budget
        )
        if completed and count is not None:
            return CountOutcome(count, "EXACT_BACKTRACK_2CYCLE", False)
        # Budget exceeded: fall through to upper-bound labeling below.

    if n <= ryser_max_n:
        matrix = admissible_matrix(subs, forbidden)
        return CountOutcome(
            permanent_ryser(matrix), "UPPER_BOUND_RYSER_2CYCLE", True
        )
    return CountOutcome(None, "STRUCTURAL_FALLBACK", False)


def ryser_count_forbidden(
    subs: list[str], forbidden: set[tuple[str, str]]
) -> int:
    return permanent_ryser(admissible_matrix(subs, forbidden))
