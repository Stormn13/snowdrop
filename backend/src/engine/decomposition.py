from __future__ import annotations

from typing import Iterable, Mapping

from .model import admissible_adjacency, validate_matching


def _tarjan_scc(nodes: list[str], arcs: dict[str, set[str]]) -> tuple[dict[str, int], list[list[str]]]:
    """Iterative Tarjan SCC. Returns (node -> component id, components)."""
    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    component_of: dict[str, int] = {}
    components: list[list[str]] = []

    for start in nodes:
        if start in indices:
            continue
        work: list[tuple[str, list[str], int]] = [(start, sorted(arcs.get(start, ())), 0)]
        indices[start] = lowlink[start] = index_counter
        index_counter += 1
        stack.append(start)
        on_stack.add(start)
        while work:
            v, neighbors, pos = work[-1]
            if pos < len(neighbors):
                w = neighbors[pos]
                work[-1] = (v, neighbors, pos + 1)
                if w not in indices:
                    indices[w] = lowlink[w] = index_counter
                    index_counter += 1
                    stack.append(w)
                    on_stack.add(w)
                    work.append((w, sorted(arcs.get(w, ())), 0))
                elif w in on_stack:
                    if indices[w] < lowlink[v]:
                        lowlink[v] = indices[w]
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    if lowlink[v] < lowlink[parent]:
                        lowlink[parent] = lowlink[v]
                if lowlink[v] == indices[v]:
                    comp: list[str] = []
                    comp_id = len(components)
                    while True:
                        w = stack.pop()
                        on_stack.remove(w)
                        component_of[w] = comp_id
                        comp.append(w)
                        if w == v:
                            break
                    components.append(comp)
    return component_of, components


def decomposition_analysis(
    subs: Iterable[str],
    forbidden: Iterable[tuple[str, str]],
    matching: Mapping[str, str] | None,
    ban_two_cycles: bool = False,
) -> dict:
    """Dulmage-Mendelsohn forced-edge / dead-edge counts (blind counts only).

    Build the giver digraph H: for each allowed edge (u, v), let w = M^-1(v);
    if w != u add arc u -> w. Then:
      * matched edge (u, M(u)) is forced in every perfect matching iff u is in
        a singleton SCC of H.
      * allowed non-matching edge (u, M(w)) (u != w) appears in some perfect
        matching iff u and w are in the same SCC; otherwise it is dead.
    """
    subs_list = list(dict.fromkeys(subs))
    if matching is None:
        return {
            "forced_pair_count": 0,
            "dead_edge_count": 0,
            "decomposition_mode": "NOT_APPLICABLE",
        }
    try:
        validate_matching(subs_list, forbidden, matching, ban_two_cycles=False)
    except ValueError:
        return {
            "forced_pair_count": 0,
            "dead_edge_count": 0,
            "decomposition_mode": "NOT_APPLICABLE",
        }

    adj = admissible_adjacency(subs_list, forbidden)
    inverse = {v: g for g, v in matching.items()}

    arcs: dict[str, set[str]] = {g: set() for g in subs_list}
    for u in subs_list:
        for v in adj[u]:
            w = inverse[v]
            if w != u:
                arcs[u].add(w)

    component_of, components = _tarjan_scc(subs_list, arcs)
    component_sizes = {i: len(comp) for i, comp in enumerate(components)}

    forced_pair_count = sum(
        1 for u in subs_list if component_sizes[component_of[u]] == 1
    )
    dead_edge_count = 0
    for u in subs_list:
        for v in adj[u]:
            w = inverse[v]
            if w != u and component_of[u] != component_of[w]:
                dead_edge_count += 1

    return {
        "forced_pair_count": forced_pair_count,
        "dead_edge_count": dead_edge_count,
        "decomposition_mode": (
            "UNCONSTRAINED_2CYCLES" if ban_two_cycles else "EXACT"
        ),
    }
