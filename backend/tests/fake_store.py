from __future__ import annotations

import copy
from typing import Iterable

from handlers.store import (
    ConditionalFailure,
    MAX_MEMBERS,
    Scope,
    assert_demo_partition,
    audit_sk,
    assign_sk,
    excl_sk,
    hist_sk,
    member_sk,
    meta_key,
)


class FakeStore:
    """In-memory stand-in for handlers.store.Store mirroring conditions."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], dict] = {}
        self.fail_next_method: str | None = None

    def _fail(self, name: str) -> None:
        if self.fail_next_method == name:
            self.fail_next_method = None
            raise ConditionalFailure(f"forced failure in {name}")

    def _get(self, pk: str, sk: str) -> dict | None:
        item = self.items.get((pk, sk))
        return copy.deepcopy(item) if item is not None else None

    def _put(self, item: dict) -> None:
        self.items[(item["PK"], item["SK"])] = copy.deepcopy(item)

    def _delete(self, pk: str, sk: str) -> None:
        self.items.pop((pk, sk), None)

    # ------------------------------------------------------------------ reads
    def get_item(self, pk: str, sk: str) -> dict | None:
        return self._get(pk, sk)

    def query_items(
        self,
        pk: str,
        begins_with: str | None = None,
        scan_forward: bool = True,
        limit: int | None = None,
    ) -> list[dict]:
        out = []
        for (item_pk, item_sk), item in self.items.items():
            if item_pk != pk:
                continue
            if begins_with is not None and not item_sk.startswith(begins_with):
                continue
            out.append((item_sk, item))
        out.sort(key=lambda pair: pair[0], reverse=not scan_forward)
        result = [copy.deepcopy(item) for _, item in out]
        if limit is not None:
            result = result[:limit]
        return result

    def query_user_members(self, user_sub: str) -> list[dict]:
        target = f"USER#{user_sub}"
        return [
            copy.deepcopy(item)
            for item in self.items.values()
            if item.get("GSI1PK") == target
        ]

    # ------------------------------------------------------------------ generic writes
    def put_item(self, item: dict, condition_expression: str | None = None, expression_names: dict | None = None) -> None:
        if condition_expression and "attribute_not_exists" in condition_expression:
            if (item["PK"], item["SK"]) in self.items:
                raise ConditionalFailure("attribute_not_exists failed")
        self._put(item)

    def put_many_atomic(self, items: Iterable[dict]) -> None:
        for item in items:
            self._put(item)

    # ------------------------------------------------------------------ high-level atomic ops
    def create_exchange_atomic(self, scope: Scope, meta: dict, host_member: dict) -> None:
        self._fail("create_exchange_atomic")
        assert_demo_partition(scope, meta["PK"])
        assert_demo_partition(scope, host_member["PK"])
        if (meta["PK"], meta["SK"]) in self.items or (host_member["PK"], host_member["SK"]) in self.items:
            raise ConditionalFailure("exchange already exists")
        self._put(meta)
        self._put(host_member)

    def add_member_atomic(self, scope: Scope, member: dict) -> None:
        self._fail("add_member_atomic")
        assert_demo_partition(scope, member["PK"])
        if (member["PK"], member["SK"]) in self.items:
            raise ConditionalFailure("member exists")
        m = self._get(*meta_key(scope))
        if not m or m.get("status") != "OPEN" or int(m.get("memberCount", 0)) >= MAX_MEMBERS:
            raise ConditionalFailure("meta condition failed")
        self._put(member)
        m["memberCount"] = int(m.get("memberCount", 0)) + 1
        self._put(m)

    def remove_member_atomic(self, scope: Scope, member_sub: str, exclusion_pairs: Iterable[tuple[str, str]] = ()) -> None:
        self._fail("remove_member_atomic")
        pk = scope.partition
        if (pk, member_sk(member_sub)) not in self.items:
            raise ConditionalFailure("member missing")
        m = self._get(*meta_key(scope))
        if not m or m.get("status") != "OPEN" or int(m.get("memberCount", 0)) <= 0:
            raise ConditionalFailure("meta condition failed")
        self._delete(pk, member_sk(member_sub))
        for u, v in exclusion_pairs:
            self._delete(pk, excl_sk(u, v))
        m["memberCount"] = int(m.get("memberCount", 0)) - 1
        self._put(m)

    def update_rules_atomic(
        self,
        scope: Scope,
        ban_two_cycles: bool,
        excluded_years: list[int],
        add_exclusions: list[dict],
        remove_exclusions: list[tuple[str, str]],
    ) -> None:
        self._fail("update_rules_atomic")
        m = self._get(*meta_key(scope))
        if not m or m.get("status") != "OPEN":
            raise ConditionalFailure("meta condition failed")
        for item in add_exclusions:
            assert_demo_partition(scope, item["PK"])
            if (item["PK"], item["SK"]) in self.items:
                raise ConditionalFailure("exclusion exists")
        for item in add_exclusions:
            self._put(item)
        for u, v in remove_exclusions:
            self._delete(scope.partition, excl_sk(u, v))
        m["banTwoCycles"] = ban_two_cycles
        m["excludedYears"] = list(excluded_years)
        self._put(m)

    def set_member_wishlist(
        self,
        scope: Scope,
        sub: str,
        city: str,
        wishlist_items: list[dict],
        shipping_note: str,
        address_line: str,
        updated_at: str,
    ) -> dict:
        self._fail("set_member_wishlist")
        pk = scope.partition
        assert_demo_partition(scope, pk)
        item = self._get(pk, member_sk(sub))
        if item is None:
            raise ConditionalFailure("member missing")
        item.update(
            {
                "city": city,
                "wishlistItems": wishlist_items,
                "shippingNote": shipping_note,
                "addressLine": address_line,
                "updatedAt": updated_at,
            }
        )
        self._put(item)
        return copy.deepcopy(item)

    def draw_atomic(
        self,
        scope: Scope,
        assignments: dict[str, str],
        new_version: int,
        expected_version: int,
        active_count: int,
        audit_item: dict,
        updated_at: str,
        ttl: int | None = None,
    ) -> None:
        self._fail("draw_atomic")
        pk = scope.partition
        assert_demo_partition(scope, pk)
        m = self._get(pk, "META")
        if (
            not m
            or m.get("status") != "OPEN"
            or int(m.get("drawVersion", 0)) != expected_version
            or int(m.get("memberCount", 0)) != active_count
        ):
            raise ConditionalFailure("draw meta condition failed")
        existing_assigns = [
            sk for (item_pk, sk) in self.items if item_pk == pk and sk.startswith("ASSIGN#")
        ]
        if existing_assigns or (audit_item["PK"], audit_item["SK"]) in self.items:
            raise ConditionalFailure("assignment/audit already exists")
        for giver, receiver in assignments.items():
            item = {
                "PK": pk,
                "SK": assign_sk(giver),
                "entity": "ASSIGN",
                "giverSub": giver,
                "receiverSub": receiver,
                "drawVersion": new_version,
                "giftBought": False,
                "reassigned": False,
                "updatedAt": updated_at,
            }
            if ttl is not None:
                item["ttl"] = ttl
            self._put(item)
        self._put(audit_item)
        m["status"] = "DRAWN"
        m["drawVersion"] = new_version
        m["boughtCount"] = 0
        m.pop("archivedAt", None)
        self._put(m)

    def set_gift_bought_atomic(
        self,
        scope: Scope,
        giver_sub: str,
        new_value: bool,
        expected_old: bool,
        expected_version: int,
        updated_at: str,
    ) -> None:
        self._fail("set_gift_bought_atomic")
        pk = scope.partition
        assert_demo_partition(scope, pk)
        assign = self._get(pk, assign_sk(giver_sub))
        if not assign or bool(assign.get("giftBought", False)) != expected_old:
            raise ConditionalFailure("assign condition failed")
        m = self._get(pk, "META")
        if not m or int(m.get("drawVersion", 0)) != expected_version:
            raise ConditionalFailure("meta version condition failed")
        assign["giftBought"] = new_value
        assign["updatedAt"] = updated_at
        self._put(assign)
        m["boughtCount"] = int(m.get("boughtCount", 0)) + (1 if new_value else -1)
        self._put(m)

    def repair_atomic(
        self,
        scope: Scope,
        dropped_sub: str,
        changed: dict[str, str],
        new_version: int,
        expected_version: int,
        active_count: int,
        new_bought_count: int,
        audit_item: dict,
        updated_at: str,
    ) -> None:
        self._fail("repair_atomic")
        pk = scope.partition
        assert_demo_partition(scope, pk)
        m = self._get(pk, "META")
        if (
            not m
            or int(m.get("drawVersion", 0)) != expected_version
            or int(m.get("memberCount", 0)) != active_count
        ):
            raise ConditionalFailure("repair meta condition failed")
        member = self._get(pk, member_sk(dropped_sub))
        if not member or member.get("status") != "ACTIVE":
            raise ConditionalFailure("member condition failed")
        if (pk, assign_sk(dropped_sub)) not in self.items:
            raise ConditionalFailure("dropped assignment missing")
        for giver in changed:
            assign = self._get(pk, assign_sk(giver))
            if not assign or assign.get("giftBought") is True:
                raise ConditionalFailure("locked assign condition failed")
        if (audit_item["PK"], audit_item["SK"]) in self.items:
            raise ConditionalFailure("audit exists")
        member["status"] = "DROPPED"
        member["updatedAt"] = updated_at
        self._put(member)
        m["memberCount"] = int(m.get("memberCount", 0)) - 1
        m["drawVersion"] = new_version
        m["boughtCount"] = new_bought_count
        self._put(m)
        self._delete(pk, assign_sk(dropped_sub))
        for giver, receiver in changed.items():
            assign = self._get(pk, assign_sk(giver))
            assign.update(
                {
                    "receiverSub": receiver,
                    "drawVersion": new_version,
                    "reassigned": True,
                    "giftBought": False,
                    "updatedAt": updated_at,
                }
            )
            self._put(assign)
        self._put(audit_item)

    def archive_atomic(
        self,
        scope: Scope,
        series_pk: str,
        year: int,
        assignments: dict[str, str],
        expected_version: int,
        archived_at: str,
        stale_giver_subs: Iterable[str] = (),
        audit_item: dict | None = None,
        ttl: int | None = None,
    ) -> None:
        self._fail("archive_atomic")
        pk = scope.partition
        assert_demo_partition(scope, pk)
        assert_demo_partition(scope, series_pk)
        m = self._get(pk, "META")
        if (
            not m
            or m.get("status") != "DRAWN"
            or int(m.get("drawVersion", 0)) != expected_version
        ):
            raise ConditionalFailure("archive meta condition failed")
        if audit_item is not None and (audit_item["PK"], audit_item["SK"]) in self.items:
            raise ConditionalFailure("audit exists")
        for giver, receiver in assignments.items():
            item = {
                "PK": series_pk,
                "SK": hist_sk(year, giver),
                "entity": "HIST",
                "year": int(year),
                "giverSub": giver,
                "receiverSub": receiver,
                "archivedFrom": scope.id,
                "archivedAt": archived_at,
            }
            if ttl is not None:
                item["ttl"] = ttl
            self._put(item)
        for giver in set(stale_giver_subs):
            self._delete(series_pk, hist_sk(year, giver))
        m["archivedAt"] = archived_at
        self._put(m)
        if audit_item is not None:
            self._put(audit_item)

    # ------------------------------------------------------------------ test helpers
    def all_items(self) -> list[dict]:
        return [copy.deepcopy(item) for item in self.items.values()]

    def find_items(self, prefix: str, sk_prefix: str = "") -> list[dict]:
        return [
            copy.deepcopy(item)
            for (pk, sk), item in self.items.items()
            if pk.startswith(prefix) and sk.startswith(sk_prefix)
        ]
