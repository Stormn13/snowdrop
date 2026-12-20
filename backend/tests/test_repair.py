import random

from engine.model import (
    InvalidMatchingError,
    validate_matching,
)
from engine.repair import repair_dropout
from engine.solver import solve_matching


def _validate_after(result, active_after, forbidden, ban_two_cycles):
    try:
        validate_matching(
            active_after, forbidden, result.new_matching, ban_two_cycles
        )
        return True
    except InvalidMatchingError:
        return False


def test_fast_path_one_edge_splice():
    subs = ["a", "b", "c", "d"]
    matching = {"a": "b", "b": "c", "c": "d", "d": "a"}
    result = repair_dropout(subs, set(), matching, dropped_sub="c")
    assert result.status == "REPAIRED"
    assert result.new_matching == {"a": "b", "b": "d", "d": "a"}
    assert result.edges_flipped == 1
    assert result.unaffected_count == 2
    assert result.changed_givers == ["b"]
    assert result.reassigned_givers == ["b"]


def test_blocked_splice_triggers_minimal_alternating_flip_preserving_other_edges():
    subs = ["a", "b", "c", "d", "e"]
    matching = {"a": "b", "b": "c", "c": "d", "d": "e", "e": "a"}
    forbidden = {("b", "d")}
    result = repair_dropout(subs, forbidden, matching, dropped_sub="c")
    assert result.status == "REPAIRED"
    active_after = ["a", "b", "d", "e"]
    assert _validate_after(result, active_after, forbidden, False)
    changed = set(result.changed_givers)
    assert result.edges_flipped == len(changed)
    assert result.unaffected_count == len(active_after) - len(changed)
    # Every non-changed, non-dropped giver keeps their exact previous receiver.
    for g in active_after:
        if g not in changed:
            assert result.new_matching[g] == matching[g]
    # Minimal flip: no single-edge splice was possible, so more than 1 edge flips.
    assert result.edges_flipped > 1


def test_locked_giver_blocks_fast_path_and_returns_manual_reset():
    subs = ["a", "b", "c", "d"]
    matching = {"a": "b", "b": "c", "c": "d", "d": "a"}
    # Dropping c: giver b would splice to d, but b already bought their gift.
    result = repair_dropout(
        subs, set(), matching, dropped_sub="c", locked_givers=["b"]
    )
    assert result.status == "MANUAL_HOST_RESET_REQUIRED"
    assert result.new_matching is None
    assert result.locked_edges_blocking is True


def test_locked_intermediate_giver_blocks_alternating_path():
    subs = ["a", "b", "c", "d"]
    matching = {"a": "b", "b": "c", "c": "d", "d": "a"}
    forbidden = {("b", "d")}
    # b->a would displace locked d, so no unlocked path remains.
    result = repair_dropout(
        subs, forbidden, matching, dropped_sub="c", locked_givers=["d"]
    )
    assert result.status == "MANUAL_HOST_RESET_REQUIRED"
    assert result.new_matching is None
    assert result.locked_edges_blocking is True


def test_repair_never_mutates_locked_edges_when_it_succeeds():
    subs = ["a", "b", "c", "d", "e", "f"]
    matching = {"a": "b", "b": "c", "c": "d", "d": "e", "e": "f", "f": "a"}
    forbidden = {("c", "e")}
    locked = ["a", "f"]  # only unaffected givers are locked
    result = repair_dropout(
        subs, forbidden, matching, dropped_sub="d", locked_givers=locked
    )
    assert result.status == "REPAIRED"
    active_after = ["a", "b", "c", "e", "f"]
    assert _validate_after(result, active_after, forbidden, False)
    for g in locked:
        assert result.new_matching[g] == matching[g]
    assert result.edges_flipped == len(result.changed_givers)
    assert result.unaffected_count == len(active_after) - result.edges_flipped


def test_dropping_member_in_two_cycle_still_repairs():
    subs = ["a", "b", "c", "d"]
    matching = {"a": "b", "b": "a", "c": "d", "d": "c"}
    result = repair_dropout(subs, set(), matching, dropped_sub="b")
    assert result.status == "REPAIRED"
    active_after = ["a", "c", "d"]
    assert _validate_after(result, active_after, set(), False)
    assert result.new_matching is not None
    # a is both original giver and original receiver of b; fast path is not possible.
    assert result.edges_flipped >= 1


def test_two_cycle_rule_guard_returns_manual_when_no_cycle_free_repair_exists():
    subs = ["a", "b", "c"]
    matching = {"a": "b", "b": "c", "c": "a"}
    result = repair_dropout(
        subs, set(), matching, dropped_sub="c", ban_two_cycles=True
    )
    assert result.status == "MANUAL_HOST_RESET_REQUIRED"
    assert result.new_matching is None
    assert result.reason == "TWO_CYCLE_BLOCKED"


def test_no_alternating_path_reports_not_locked():
    subs = ["a", "b", "c", "d"]
    matching = {"a": "b", "b": "c", "c": "d", "d": "a"}
    # Drop c: b must reach d; forbid b->d and all b outgoing edges leave b stuck.
    forbidden = {("b", "d"), ("b", "a")}
    result = repair_dropout(subs, forbidden, matching, dropped_sub="c")
    assert result.status == "MANUAL_HOST_RESET_REQUIRED"
    assert result.new_matching is None
    assert result.locked_edges_blocking is False
    assert result.reason == "NO_ALTERNATING_PATH"


def test_random_repairs_preserve_invariants_and_unaffected_edges():
    rng = random.Random(2026)
    for _ in range(60):
        n = rng.randint(4, 7)
        subs = [f"m{i}" for i in range(n)]
        forbidden = set()
        for u in subs:
            for v in subs:
                if u != v and rng.random() < 0.15:
                    forbidden.add((u, v))
        ban = rng.random() < 0.4
        solved = solve_matching(
            subs, forbidden, ban_two_cycles=ban, seed=rng.randint(0, 10_000)
        )
        if solved.status != "FOUND":
            continue
        matching = solved.matching
        dropped = rng.choice(subs)
        locked = [g for g in subs if g != dropped and rng.random() < 0.2]
        result = repair_dropout(
            subs, forbidden, matching, dropped, locked_givers=locked, ban_two_cycles=ban
        )
        active_after = [s for s in subs if s != dropped]
        if result.status == "MANUAL_HOST_RESET_REQUIRED":
            assert result.new_matching is None
            assert result.edges_flipped == 0
            continue
        assert result.status == "REPAIRED"
        assert _validate_after(result, active_after, forbidden, ban)
        changed = set(result.changed_givers)
        for g in active_after:
            if g not in changed:
                assert result.new_matching[g] == matching[g]
            if g in locked:
                assert g not in changed
                assert result.new_matching[g] == matching[g]
        assert result.edges_flipped == len(changed)
        assert result.unaffected_count == len(active_after) - len(changed)
        assert result.reassigned_givers == result.changed_givers
