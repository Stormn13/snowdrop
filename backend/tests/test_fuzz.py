import random

from brute import (
    brute_decomposition_counts,
    brute_permanent,
    valid_matchings,
)
from engine.decomposition import decomposition_analysis
from engine.feasibility import compute_analysis
from engine.model import (
    admissible_matrix,
    build_forbidden,
    validate_matching,
)
from engine.repair import repair_dropout
from engine.ryser import count_valid_draws, permanent_ryser
from engine.solver import solve_matching


def _random_graph(rng, n, density):
    subs = [f"m{i}" for i in range(n)]
    forbidden = set()
    for u in subs:
        for v in subs:
            if u != v and rng.random() < density:
                forbidden.add((u, v))
    return subs, forbidden


def test_fuzz_engine_invariants_and_brute_cross_checks():
    rng = random.Random(20261220)
    trials = 140
    for trial in range(trials):
        n = rng.randint(3, 9)
        subs = [f"m{i}" for i in range(n)]
        density = rng.choice([0.0, 0.1, 0.2, 0.3, 0.45])
        forbidden = set()
        for u in subs:
            for v in subs:
                if u != v and rng.random() < density:
                    forbidden.add((u, v))
        ban = rng.random() < 0.35
        seed = rng.randint(0, 1_000_000)

        solved = solve_matching(subs, forbidden, ban_two_cycles=ban, seed=seed)
        if solved.status == "FOUND":
            validate_matching(subs, forbidden, solved.matching, ban)
            if ban:
                for u, v in solved.matching.items():
                    assert solved.matching.get(v) != u or u == v

        # Exact brute-force comparisons for small n.
        if n <= 6:
            brute_all = valid_matchings(subs, forbidden, ban_two_cycles=False)
            brute_ban = valid_matchings(subs, forbidden, ban_two_cycles=True)

            unconstrained = count_valid_draws(subs, forbidden, ban_two_cycles=False)
            assert unconstrained.count_mode == "EXACT_RYSER"
            assert unconstrained.count == len(brute_all)
            assert permanent_ryser(admissible_matrix(subs, forbidden)) == len(brute_all)

            constrained = count_valid_draws(subs, forbidden, ban_two_cycles=True)
            if constrained.count_mode == "EXACT_BACKTRACK_2CYCLE":
                assert constrained.count == len(brute_ban)

            analysis_un = compute_analysis(
                subs,
                manual_exclusions=list(forbidden),
                ban_two_cycles=False,
                seed=seed,
            )
            assert analysis_un["feasible"] == (len(brute_all) > 0)
            assert analysis_un["valid_draw_count"] == len(brute_all)

            analysis_ban = compute_analysis(
                subs,
                manual_exclusions=list(forbidden),
                ban_two_cycles=True,
                seed=seed,
            )
            # For n <= 6 the constrained count is exact within budget.
            assert analysis_ban["count_mode"] == "EXACT_BACKTRACK_2CYCLE"
            assert analysis_ban["feasible"] == (len(brute_ban) > 0)
            assert analysis_ban["valid_draw_count"] == len(brute_ban)

            if solved.status == "FOUND" and not ban:
                decomp = decomposition_analysis(subs, forbidden, solved.matching)
                assert (
                    decomp["forced_pair_count"],
                    decomp["dead_edge_count"],
                ) == brute_decomposition_counts(subs, forbidden)

        # Repairs on found matchings.
        if solved.status == "FOUND":
            dropped = rng.choice(subs)
            locked = [g for g in subs if g != dropped and rng.random() < 0.25]
            repaired = repair_dropout(
                subs,
                forbidden,
                solved.matching,
                dropped,
                locked_givers=locked,
                ban_two_cycles=ban,
            )
            active_after = [s for s in subs if s != dropped]
            if repaired.status == "REPAIRED":
                validate_matching(active_after, forbidden, repaired.new_matching, ban)
                changed = set(repaired.changed_givers)
                for g in active_after:
                    if g not in changed:
                        assert repaired.new_matching[g] == solved.matching[g]
                    if g in locked:
                        assert g not in changed
                assert repaired.edges_flipped == len(changed)
                assert repaired.unaffected_count == len(active_after) - len(changed)
            else:
                assert repaired.new_matching is None
                assert repaired.status == "MANUAL_HOST_RESET_REQUIRED"


def test_fuzz_ryser_random_matrices():
    rng = random.Random(555)
    for _ in range(80):
        n = rng.randint(1, 6)
        matrix = [[rng.randint(0, 1) for _ in range(n)] for _ in range(n)]
        assert permanent_ryser(matrix) == brute_permanent(matrix)


def test_fuzz_history_merging_in_analysis():
    rng = random.Random(999)
    for _ in range(40):
        n = rng.randint(3, 6)
        subs = [f"m{i}" for i in range(n)]
        history = []
        for year in (2024, 2025):
            givers = list(subs)
            rng.shuffle(givers)
            receivers = list(subs)
            rng.shuffle(receivers)
            for g, r in zip(givers, receivers):
                history.append((year, g, r))
        # Include a departed member in history; must be ignored.
        history.append((2024, "ghost", subs[0]))
        history.append((2024, subs[0], "ghost"))
        years = [2024] if rng.random() < 0.5 else [2024, 2025]
        manual = []
        for u in subs:
            for v in subs:
                if u != v and rng.random() < 0.15:
                    manual.append((u, v))
        forbidden = build_forbidden(subs, manual, history, years)
        analysis = compute_analysis(
            subs,
            manual_exclusions=manual,
            history_pairs=history,
            excluded_years=years,
            ban_two_cycles=rng.random() < 0.4,
            seed=rng.randint(0, 10_000),
        )
        # Sanity: no forbidden edge mentions ghost.
        assert all("ghost" not in e for e in forbidden)
        assert analysis["valid_draw_count"] is not None
