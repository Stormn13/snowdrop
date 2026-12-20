from __future__ import annotations

import itertools

from engine.model import InvalidMatchingError, validate_matching


def all_matchings(subs):
    subs_list = list(subs)
    for perm in itertools.permutations(subs_list):
        yield dict(zip(subs_list, perm))


def valid_matchings(subs, forbidden, ban_two_cycles=False):
    out = []
    for matching in all_matchings(subs):
        try:
            validate_matching(subs, forbidden, matching, ban_two_cycles)
            out.append(matching)
        except InvalidMatchingError:
            continue
    return out


def brute_permanent(matrix):
    n = len(matrix)
    if n == 0:
        return 1
    total = 0
    for perm in itertools.permutations(range(n)):
        prod = 1
        for i in range(n):
            prod *= matrix[i][perm[i]]
            if prod == 0:
                break
        total += prod
    return total


def brute_decomposition_counts(subs, forbidden):
    subs_list = list(subs)
    matchings = valid_matchings(subs_list, forbidden, ban_two_cycles=False)
    if not matchings:
        return None
    forced = 0
    for u in subs_list:
        receivers = {m[u] for m in matchings}
        if len(receivers) == 1:
            forced += 1
    used_edges = {(u, m[u]) for m in matchings for u in subs_list}
    dead = 0
    for u in subs_list:
        for v in subs_list:
            if u != v and (u, v) not in forbidden and (u, v) not in used_edges:
                dead += 1
    return forced, dead
