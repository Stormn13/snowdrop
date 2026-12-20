from __future__ import annotations

from collections import deque
from typing import Iterable, Mapping

from .model import (
    InvalidMatchingError,
    RepairResult,
    admissible_adjacency,
    validate_matching,
)


def _bfs_augmenting_path(
    active_after: list[str],
    adj: dict[str, list[str]],
    cur: dict[str, str],
    inv_after: dict[str, str],
    start_giver: str,
    target_receiver: str,
    locked: set[str],
    ignore_locks: bool,
) -> dict[str, str] | None:
    """Shortest alternating path from unmatched giver to unmatched receiver.

    Returns new assignments (giver -> receiver) along the path, or None.
    Edges along the path are the new unmatched edges; flipping assigns each
    path giver its outgoing receiver.
    """
    active_set = set(active_after)
    locked_set = set() if ignore_locks else set(locked)
    visited = {start_giver}
    parent: dict[str, tuple[str, str]] = {}
    queue: deque[str] = deque([start_giver])

    while queue:
        u = queue.popleft()
        current_match = cur.get(u)
        for v in adj[u]:
            if v not in active_set:
                continue
            if current_match is not None and v == current_match:
                continue
            displaced_giver = inv_after.get(v)
            if displaced_giver is not None and displaced_giver in locked_set:
                continue
            if v == target_receiver:
                # Reconstruct: final transition (u -> target_receiver)
                new_assign: dict[str, str] = {u: target_receiver}
                node = u
                while node != start_giver:
                    prev, prev_v = parent[node]
                    new_assign[prev] = prev_v
                    node = prev
                return new_assign
            if displaced_giver is None or displaced_giver in visited:
                continue
            visited.add(displaced_giver)
            parent[displaced_giver] = (u, v)
            queue.append(displaced_giver)
    return None


def repair_dropout(
    subs: Iterable[str],
    forbidden: Iterable[tuple[str, str]],
    matching: Mapping[str, str],
    dropped_sub: str,
    locked_givers: Iterable[str] = (),
    ban_two_cycles: bool = False,
) -> RepairResult:
    """Repair a matching after dropped_sub leaves.

    Minimizes disturbed assignments: tries a 1-edge splice first, then the
    shortest alternating augmenting path that skips locked (gift-bought)
    assignments. Never mutates locked assignments; returns
    MANUAL_HOST_RESET_REQUIRED when no unlocked repair exists.
    """
    subs_list = list(dict.fromkeys(subs))
    subs_set = set(subs_list)
    if dropped_sub not in subs_set:
        raise ValueError(f"dropped member not active: {dropped_sub}")
    forbidden_set = set(forbidden)
    allowed_subset = [
        (u, v) for (u, v) in forbidden_set if u in subs_set and v in subs_set
    ]
    validate_matching(subs_list, allowed_subset, matching, ban_two_cycles)
    matching_dict = dict(matching)

    inverse = {v: g for g, v in matching_dict.items()}
    g_d = inverse.get(dropped_sub)
    r_d = matching_dict.get(dropped_sub)
    if g_d is None or r_d is None:
        raise ValueError("matching must assign a giver and receiver for dropped member")

    active_after = [s for s in subs_list if s != dropped_sub]
    n_after = len(active_after)
    locked = {g for g in locked_givers if g in subs_set}
    adj = admissible_adjacency(subs_list, forbidden_set)
    adj_sets = {g: set(rs) for g, rs in adj.items()}

    # Current matching restricted to surviving members (G_D unmatched).
    cur: dict[str, str] = {}
    inv_after: dict[str, str] = {}
    for g in active_after:
        if g == g_d:
            continue
        r = matching_dict[g]
        cur[g] = r
        inv_after[r] = g

    def _locked_unchanged(candidate: Mapping[str, str]) -> bool:
        return all(candidate.get(g) == matching_dict[g] for g in locked if g in active_after)

    # Fast path: 1-edge splice G_D -> R_D.
    if (
        g_d != r_d
        and g_d not in locked
        and r_d in adj_sets[g_d]
    ):
        candidate = dict(cur)
        candidate[g_d] = r_d
        try:
            validate_matching(active_after, forbidden_set, candidate, ban_two_cycles)
            if _locked_unchanged(candidate):
                return RepairResult(
                    status="REPAIRED",
                    new_matching=candidate,
                    changed_givers=[g_d],
                    edges_flipped=1,
                    unaffected_count=max(n_after - 1, 0),
                    locked_edges_blocking=False,
                    reason=None,
                    reassigned_givers=[g_d],
                )
        except InvalidMatchingError:
            pass

    def _diagnose_no_path() -> RepairResult:
        diag = _bfs_augmenting_path(
            active_after, adj, cur, inv_after, g_d, r_d, locked, ignore_locks=True
        )
        locked_blocking = diag is not None
        return RepairResult(
            status="MANUAL_HOST_RESET_REQUIRED",
            new_matching=None,
            changed_givers=[],
            edges_flipped=0,
            unaffected_count=0,
            locked_edges_blocking=locked_blocking,
            reason=(
                "LOCKED_EDGES_BLOCKING" if locked_blocking else "NO_ALTERNATING_PATH"
            ),
            reassigned_givers=[],
        )

    # If the dropped member's giver already bought their gift, any repair would
    # disturb a locked assignment.
    if g_d in locked:
        return _diagnose_no_path()

    # General path: shortest alternating BFS, skipping locked givers.
    # 2-cycle guard: if the resulting matching violates ban_two_cycles, ban the
    # newly added edge(s) that close the 2-cycle and retry.
    temp_forbidden = set(forbidden_set)
    attempts = 0
    max_attempts = max(2 * len(subs_list), 4)
    primary_found_no_path = False
    while attempts <= max_attempts:
        adj_local = admissible_adjacency(subs_list, temp_forbidden)
        new_assign = _bfs_augmenting_path(
            active_after, adj_local, cur, inv_after, g_d, r_d, locked, ignore_locks=False
        )
        if new_assign is None:
            if attempts == 0:
                primary_found_no_path = True
            break
        candidate = dict(cur)
        candidate.update(new_assign)
        try:
            validate_matching(active_after, forbidden_set, candidate, ban_two_cycles)
            if not _locked_unchanged(candidate):
                # Should be impossible: locked givers are never visited.
                break
            changed = sorted(new_assign.keys())
            return RepairResult(
                status="REPAIRED",
                new_matching=candidate,
                changed_givers=changed,
                edges_flipped=len(changed),
                unaffected_count=max(n_after - len(changed), 0),
                locked_edges_blocking=False,
                reason=None,
                reassigned_givers=changed,
            )
        except InvalidMatchingError:
            bad_new_edges = [
                (u, v)
                for (u, v) in new_assign.items()
                if v != u and candidate.get(v) == u
            ]
            if not bad_new_edges:
                break
            for edge in bad_new_edges:
                temp_forbidden.add(edge)
            attempts += 1

    if primary_found_no_path:
        return _diagnose_no_path()
    return RepairResult(
        status="MANUAL_HOST_RESET_REQUIRED",
        new_matching=None,
        changed_givers=[],
        edges_flipped=0,
        unaffected_count=0,
        locked_edges_blocking=False,
        reason="TWO_CYCLE_BLOCKED",
        reassigned_givers=[],
    )
