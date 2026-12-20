from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping

HistoryPair = tuple[int, str, str]  # (year, giver_sub, receiver_sub)


class InvalidMatchingError(ValueError):
    """Raised when a candidate matching violates a hard invariant."""


@dataclass(frozen=True)
class HistoryRecord:
    year: int
    giver_sub: str
    receiver_sub: str


@dataclass(frozen=True)
class SolverResult:
    status: str  # "FOUND" | "INFEASIBLE" | "SEARCH_LIMIT"
    matching: dict[str, str] | None = None


@dataclass(frozen=True)
class CountOutcome:
    count: int | None
    count_mode: str
    upper_bound: bool


@dataclass(frozen=True)
class Bottleneck:
    violating_givers: int | None
    available_recipients: int | None
    message: str

    def to_dict(self) -> dict:
        return {
            "violating_givers": self.violating_givers,
            "available_recipients": self.available_recipients,
            "message": self.message,
        }


@dataclass(frozen=True)
class RepairResult:
    status: str  # "REPAIRED" | "MANUAL_HOST_RESET_REQUIRED"
    new_matching: dict[str, str] | None = None
    changed_givers: list[str] = field(default_factory=list)
    edges_flipped: int = 0
    unaffected_count: int = 0
    locked_edges_blocking: bool = False
    reason: str | None = None
    reassigned_givers: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "changed_givers": list(self.changed_givers),
            "edges_flipped": self.edges_flipped,
            "unaffected_count": self.unaffected_count,
            "locked_edges_blocking": self.locked_edges_blocking,
            "reason": self.reason,
            "reassigned_givers": list(self.reassigned_givers),
        }


def _unique_subs(subs: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(subs))


def sanitize_manual_exclusions(
    subs: Iterable[str], manual_exclusions: Iterable[tuple[str, str]]
) -> list[tuple[str, str]]:
    members = set(_unique_subs(subs))
    seen: set[tuple[str, str]] = set()
    out: list[tuple[str, str]] = []
    for u, v in manual_exclusions:
        if u in members and v in members and u != v and (u, v) not in seen:
            seen.add((u, v))
            out.append((u, v))
    return out


def normalize_history(history_pairs: Iterable[HistoryPair]) -> list[HistoryRecord]:
    out: list[HistoryRecord] = []
    for item in history_pairs:
        if isinstance(item, HistoryRecord):
            out.append(item)
        else:
            year, giver, receiver = item
            out.append(HistoryRecord(int(year), giver, receiver))
    return out


def build_forbidden(
    subs: Iterable[str],
    manual_exclusions: Iterable[tuple[str, str]] = (),
    history_pairs: Iterable[HistoryPair] = (),
    excluded_years: Iterable[int] = (),
) -> set[tuple[str, str]]:
    """Merge manual exclusions with selected past-year history pairs.

    History edges are only included when both endpoints are current members
    and differ from each other (departed members are ignored).
    """
    subs_list = _unique_subs(subs)
    members = set(subs_list)
    forbidden: set[tuple[str, str]] = set(sanitize_manual_exclusions(subs_list, manual_exclusions))
    years = {int(y) for y in excluded_years}
    if years:
        for rec in normalize_history(history_pairs):
            if (
                rec.year in years
                and rec.giver_sub in members
                and rec.receiver_sub in members
                and rec.giver_sub != rec.receiver_sub
            ):
                forbidden.add((rec.giver_sub, rec.receiver_sub))
    return forbidden


def admissible_adjacency(
    subs: Iterable[str], forbidden: Iterable[tuple[str, str]]
) -> dict[str, list[str]]:
    subs_list = _unique_subs(subs)
    forbidden_set = set(forbidden)
    return {
        g: sorted(
            r for r in subs_list if r != g and (g, r) not in forbidden_set
        )
        for g in subs_list
    }


def admissible_matrix(
    subs: Iterable[str], forbidden: Iterable[tuple[str, str]]
) -> list[list[int]]:
    subs_list = _unique_subs(subs)
    forbidden_set = set(forbidden)
    return [
        [1 if (r != g and (g, r) not in forbidden_set) else 0 for r in subs_list]
        for g in subs_list
    ]


def validate_matching(
    subs: Iterable[str],
    forbidden: Iterable[tuple[str, str]],
    matching: Mapping[str, str] | None,
    ban_two_cycles: bool = False,
) -> bool:
    subs_list = _unique_subs(subs)
    subs_set = set(subs_list)
    if matching is None:
        raise InvalidMatchingError("matching is None")
    if set(matching.keys()) != subs_set:
        raise InvalidMatchingError("giver set does not match active members")
    receivers = list(matching.values())
    if len(receivers) != len(subs_set) or set(receivers) != subs_set:
        raise InvalidMatchingError("matching is not a bijection (duplicate or missing receiver)")
    forbidden_set = set(forbidden)
    for u, v in matching.items():
        if u == v:
            raise InvalidMatchingError(f"self-loop not allowed: {u}")
        if (u, v) in forbidden_set:
            raise InvalidMatchingError(f"forbidden edge used: {u} -> {v}")
    if ban_two_cycles:
        for u, v in matching.items():
            if u != v and matching.get(v) == u:
                raise InvalidMatchingError(f"2-cycle not allowed: {u} <-> {v}")
    return True


def is_valid_matching(
    subs: Iterable[str],
    forbidden: Iterable[tuple[str, str]],
    matching: Mapping[str, str] | None,
    ban_two_cycles: bool = False,
) -> bool:
    try:
        validate_matching(subs, forbidden, matching, ban_two_cycles)
        return True
    except InvalidMatchingError:
        return False
