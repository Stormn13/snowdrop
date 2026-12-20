from __future__ import annotations

from collections import deque
from typing import Iterable

from .decomposition import decomposition_analysis
from .model import (
    Bottleneck,
    CountOutcome,
    HistoryPair,
    admissible_adjacency,
    admissible_matrix,
    build_forbidden,
    normalize_history,
    sanitize_manual_exclusions,
)
from .ryser import (
    CONSTRAINED_NODE_BUDGET,
    EXACT_CONSTRAINED_MAX_N,
    EXACT_RYSER_MAX_N,
    count_valid_draws,
    permanent_ryser,
    ryser_count_forbidden,
)
from .solver import _kuhn_max_matching, solve_matching

CANDIDATE_RANKING_MAX_N = 10
TOP_CANDIDATES = 10


def hall_bottleneck(
    subs: Iterable[str], forbidden: Iterable[tuple[str, str]]
) -> Bottleneck | None:
    """Blind Hall violator counts from a maximum matching (None if perfect)."""
    subs_list = list(dict.fromkeys(subs))
    adj = admissible_adjacency(subs_list, forbidden)
    max_match = _kuhn_max_matching(subs_list, adj)
    if len(max_match) == len(subs_list):
        return None
    inverse = {r: g for g, r in max_match.items()}
    unmatched = [g for g in subs_list if g not in max_match]
    visited_l: set[str] = set()
    visited_r: set[str] = set()
    queue: deque[str] = deque()
    for g in unmatched:
        visited_l.add(g)
        queue.append(g)
    while queue:
        g = queue.popleft()
        matched_r = max_match.get(g)
        for r in adj[g]:
            if matched_r is not None and r == matched_r:
                continue
            if r in visited_r:
                continue
            visited_r.add(r)
            g2 = inverse.get(r)
            if g2 is not None and g2 not in visited_l:
                visited_l.add(g2)
                queue.append(g2)
    violating = len(visited_l)
    available = len(visited_r)
    giver_word = "giver" if violating == 1 else "givers"
    share_word = "shares" if violating == 1 else "share"
    recipient_word = "recipient" if available == 1 else "recipients"
    return Bottleneck(
        violating_givers=violating,
        available_recipients=available,
        message=(
            f"{violating} {giver_word} {share_word} only "
            f"{available} allowed {recipient_word}"
        ),
    )


def _two_cycle_bottleneck() -> Bottleneck:
    return Bottleneck(
        violating_givers=None,
        available_recipients=None,
        message=(
            "No valid draw exists: every valid bijection contains a mutual swap "
            "(2-cycle). Disable the no-mutual-swaps rule or change exclusions."
        ),
    )


def _resolve_feasibility(
    subs: list[str],
    forbidden: set[tuple[str, str]],
    ban_two_cycles: bool,
    count_outcome: CountOutcome,
    seed: int | None,
    constrained_node_budget: int,
) -> tuple[bool | None, dict[str, str] | None]:
    if count_outcome.count is not None and not count_outcome.upper_bound:
        if count_outcome.count == 0:
            return False, None
        result = solve_matching(
            subs,
            forbidden,
            ban_two_cycles,
            seed=seed,
            node_budget=constrained_node_budget,
        )
        if result.status == "FOUND":
            return True, result.matching
        return True, None

    if count_outcome.count == 0:
        return False, None

    result = solve_matching(
        subs,
        forbidden,
        ban_two_cycles,
        seed=seed,
        node_budget=constrained_node_budget,
    )
    if result.status == "FOUND":
        return True, result.matching
    if result.status == "INFEASIBLE":
        return False, None
    return None, None


def _rule_specs(
    manual: list[tuple[str, str]], years: list[int]
) -> list[dict]:
    specs: list[dict] = []
    for u, v in manual:
        specs.append({"kind": "EXCLUSION", "from_sub": u, "to_sub": v})
    for y in sorted(set(years)):
        specs.append({"kind": "YEAR", "year": int(y)})
    return specs


def _forbidden_without_rule(
    subs: list[str],
    manual: list[tuple[str, str]],
    history: list,
    years: list[int],
    rule: dict,
) -> set[tuple[str, str]]:
    if rule["kind"] == "EXCLUSION":
        target = (rule["from_sub"], rule["to_sub"])
        manual_wo = [p for p in manual if p != target]
        return build_forbidden(subs, manual_wo, history, years)
    year = int(rule["year"])
    years_wo = [y for y in years if y != year]
    return build_forbidden(subs, manual, history, years_wo)


def compute_analysis(
    subs: Iterable[str],
    manual_exclusions: Iterable[tuple[str, str]] = (),
    history_pairs: Iterable[HistoryPair] = (),
    excluded_years: Iterable[int] = (),
    ban_two_cycles: bool = False,
    seed: int | None = None,
    ryser_max_n: int = EXACT_RYSER_MAX_N,
    exact_constrained_max_n: int = EXACT_CONSTRAINED_MAX_N,
    constrained_node_budget: int = CONSTRAINED_NODE_BUDGET,
    candidate_ranking_max_n: int = CANDIDATE_RANKING_MAX_N,
) -> dict:
    """Full blind pre-draw analysis for the host (no pair identities revealed)."""
    subs_list = list(dict.fromkeys(subs))
    n = len(subs_list)
    manual = sanitize_manual_exclusions(subs_list, manual_exclusions)
    history = normalize_history(history_pairs)
    years = sorted({int(y) for y in excluded_years})

    current_forbidden = build_forbidden(subs_list, manual, history, years)
    count_outcome = count_valid_draws(
        subs_list,
        current_forbidden,
        ban_two_cycles,
        ryser_max_n=ryser_max_n,
        exact_constrained_max_n=exact_constrained_max_n,
        constrained_node_budget=constrained_node_budget,
    )
    feasible, matching = _resolve_feasibility(
        subs_list,
        current_forbidden,
        ban_two_cycles,
        count_outcome,
        seed,
        constrained_node_budget,
    )

    bottleneck: Bottleneck | None = None
    if feasible is False:
        hall = hall_bottleneck(subs_list, current_forbidden)
        bottleneck = hall if hall is not None else _two_cycle_bottleneck()

    decomp = decomposition_analysis(
        subs_list, current_forbidden, matching if feasible is True else None, ban_two_cycles
    )

    rules = _rule_specs(manual, years)

    # --- Rule damage ranking ---
    if n <= ryser_max_n and not ban_two_cycles:
        rule_damage_mode = "EXACT"
        base_ryser = ryser_count_forbidden(subs_list, current_forbidden)
        rule_damage = []
        for rule in rules:
            forbidden_wo = _forbidden_without_rule(subs_list, manual, history, years, rule)
            without = ryser_count_forbidden(subs_list, forbidden_wo)
            rule_damage.append({**rule, "lost_draws": without - base_ryser})
    elif n <= ryser_max_n and ban_two_cycles:
        rule_damage_mode = "UPPER_BOUND"
        base_ryser = ryser_count_forbidden(subs_list, current_forbidden)
        rule_damage = []
        for rule in rules:
            forbidden_wo = _forbidden_without_rule(subs_list, manual, history, years, rule)
            without = ryser_count_forbidden(subs_list, forbidden_wo)
            rule_damage.append({**rule, "lost_draws": without - base_ryser})
    else:
        rule_damage_mode = "STRUCTURAL"
        rule_damage = [{**rule, "lost_draws": None} for rule in rules]
    rule_damage.sort(key=lambda r: (-(r["lost_draws"] if r["lost_draws"] is not None else -1),))

    # --- Candidate un-added rules ranking ---
    if (not ban_two_cycles and n <= min(candidate_ranking_max_n, ryser_max_n)) or (
        ban_two_cycles and n <= ryser_max_n
    ):
        candidate_mode = "EXACT" if not ban_two_cycles else "UPPER_BOUND"
        base_ryser = ryser_count_forbidden(subs_list, current_forbidden)
        candidates: list[dict] = []
        for u in subs_list:
            for v in subs_list:
                if u == v or (u, v) in current_forbidden:
                    continue
                edge_forbidden = set(current_forbidden)
                edge_forbidden.add((u, v))
                without = ryser_count_forbidden(subs_list, edge_forbidden)
                candidates.append(
                    {"from_sub": u, "to_sub": v, "lost_draws": base_ryser - without}
                )
        candidates.sort(key=lambda c: (-c["lost_draws"], c["from_sub"], c["to_sub"]))
        candidate_rules = candidates[:TOP_CANDIDATES]
    else:
        candidate_mode = "STRUCTURAL"
        adj = admissible_adjacency(subs_list, current_forbidden)
        out_deg = {u: len(adj[u]) for u in subs_list}
        in_deg = {v: sum(1 for u in subs_list if v in set(adj[u])) for v in subs_list}
        structural: list[dict] = []
        for u in subs_list:
            for v in subs_list:
                if u == v or (u, v) in current_forbidden:
                    continue
                score = (n - out_deg[u]) + (n - in_deg[v])
                structural.append(
                    {
                        "from_sub": u,
                        "to_sub": v,
                        "lost_draws": None,
                        "structural_score": score,
                    }
                )
        structural.sort(
            key=lambda c: (-c["structural_score"], c["from_sub"], c["to_sub"])
        )
        candidate_rules = structural[:TOP_CANDIDATES]

    # --- Single-rule restoration options when impossible ---
    restorable_by: list[dict] = []
    if feasible is False:
        for rule in rules:
            forbidden_wo = _forbidden_without_rule(subs_list, manual, history, years, rule)
            outcome_wo = count_valid_draws(
                subs_list,
                forbidden_wo,
                ban_two_cycles,
                ryser_max_n=ryser_max_n,
                exact_constrained_max_n=exact_constrained_max_n,
                constrained_node_budget=constrained_node_budget,
            )
            feasible_wo, _ = _resolve_feasibility(
                subs_list,
                forbidden_wo,
                ban_two_cycles,
                outcome_wo,
                seed,
                constrained_node_budget,
            )
            if feasible_wo is True:
                restorable_by.append(
                    {
                        **rule,
                        "valid_draw_count": outcome_wo.count,
                        "count_mode": outcome_wo.count_mode,
                        "upper_bound": outcome_wo.upper_bound,
                    }
                )
        restorable_by.sort(
            key=lambda r: (
                r["valid_draw_count"] is None,
                -(r["valid_draw_count"] if r["valid_draw_count"] is not None else 0),
            )
        )

    return {
        "feasible": feasible,
        "count_mode": count_outcome.count_mode,
        "valid_draw_count": count_outcome.count,
        "upper_bound": count_outcome.upper_bound,
        "bottleneck": bottleneck.to_dict() if bottleneck is not None else None,
        "forced_pair_count": decomp["forced_pair_count"],
        "dead_edge_count": decomp["dead_edge_count"],
        "decomposition_mode": decomp["decomposition_mode"],
        "rule_damage": rule_damage,
        "rule_damage_mode": rule_damage_mode,
        "candidate_rules": candidate_rules,
        "ranking_mode": candidate_mode,
        "restorable_by": restorable_by,
    }
