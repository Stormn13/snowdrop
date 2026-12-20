from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Iterable

from .errors import ApiError

MAX_MEMBERS = 40
MAX_EXCLUSIONS = 40
MAX_WISHLIST_ITEMS = 30
DEMO_TTL_SECONDS = 7200


class ConditionalFailure(Exception):
    """Raised when a conditional write or transaction condition fails."""


@dataclass(frozen=True)
class Scope:
    kind: str  # "real" | "demo"
    id: str

    @property
    def partition(self) -> str:
        return f"EX#{self.id}" if self.kind == "real" else f"DEMO#{self.id}"

    def series_partition(self, series_id: str | None = None) -> str:
        if self.kind == "demo":
            return f"DEMO_SERIES#{self.id}"
        return f"SERIES#{series_id}"


def assert_demo_partition(scope: Scope, partition: str) -> None:
    if scope.kind != "demo":
        return
    allowed = {scope.partition, scope.series_partition()}
    if partition not in allowed:
        raise ApiError(
            403,
            "DEMO_SCOPE_VIOLATION",
            "Demo endpoints may only access sandbox data.",
        )


def meta_key(scope: Scope) -> tuple[str, str]:
    return scope.partition, "META"


def member_sk(sub: str) -> str:
    return f"MEMBER#{sub}"


def member_key(scope: Scope, sub: str) -> tuple[str, str]:
    return scope.partition, member_sk(sub)


def excl_sk(u: str, v: str) -> str:
    return f"EXCL#{u}#{v}"


def excl_key(scope: Scope, u: str, v: str) -> tuple[str, str]:
    return scope.partition, excl_sk(u, v)


def assign_sk(giver_sub: str) -> str:
    return f"ASSIGN#{giver_sub}"


def assign_key(scope: Scope, giver_sub: str) -> tuple[str, str]:
    return scope.partition, assign_sk(giver_sub)


def audit_sk(created_iso: str, event_id: str) -> str:
    return f"AUDIT#{created_iso}#{event_id}"


def audit_key(scope: Scope, created_iso: str, event_id: str) -> tuple[str, str]:
    return scope.partition, audit_sk(created_iso, event_id)


def hist_sk(year: int, giver_sub: str) -> str:
    return f"HIST#{int(year)}#{giver_sub}"


def _key_av(pk: str, sk: str) -> dict:
    return {"PK": {"S": pk}, "SK": {"S": sk}}


def _normalize_numbers(value: Any) -> Any:
    """Convert DynamoDB Decimal values into JSON-serializable int/float."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _normalize_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize_numbers(v) for v in value]
    return value


class Store:
    """DynamoDB repository. boto3 is imported lazily so local tests need it not installed."""

    def __init__(self, table_name: str, client: Any | None = None) -> None:
        self.table_name = table_name
        self._client = client
        self._serializer = None
        self._deserializer = None

    def _ensure(self) -> None:
        if self._client is None:
            import boto3  # type: ignore
            from boto3.dynamodb.types import TypeDeserializer, TypeSerializer  # type: ignore

            self._client = boto3.client("dynamodb")
            self._serializer = TypeSerializer()
            self._deserializer = TypeDeserializer()
        if self._serializer is None:
            from boto3.dynamodb.types import TypeDeserializer, TypeSerializer  # type: ignore

            self._serializer = TypeSerializer()
            self._deserializer = TypeDeserializer()

    def _serialize(self, value: Any) -> dict:
        self._ensure()
        return self._serializer.serialize(value)

    def _serialize_item(self, item: dict) -> dict:
        return {k: self._serialize(v) for k, v in item.items()}

    def _deserialize_item(self, item: dict) -> dict:
        self._ensure()
        return {
            k: _normalize_numbers(self._deserializer.deserialize(v))
            for k, v in item.items()
        }

    def _serialize_values(self, values: dict | None) -> dict | None:
        if not values:
            return None
        return {k: self._serialize(v) for k, v in values.items()}

    @staticmethod
    def _is_conditional_failure(exc: Exception) -> bool:
        response = getattr(exc, "response", None) or {}
        code = (response.get("Error") or {}).get("Code") or response.get("Code")
        return code in {
            "ConditionalCheckFailedException",
            "TransactionCanceledException",
        }

    def _call(self, operation: str, **kwargs: Any) -> dict:
        self._ensure()
        try:
            return getattr(self._client, operation)(**kwargs)
        except Exception as exc:  # noqa: BLE001 - mapped to ConditionalFailure when applicable
            if self._is_conditional_failure(exc):
                raise ConditionalFailure(str(exc)) from exc
            raise

    # ------------------------------------------------------------------ reads
    def get_item(self, pk: str, sk: str) -> dict | None:
        response = self._call(
            "get_item", TableName=self.table_name, Key=_key_av(pk, sk)
        )
        item = response.get("Item")
        return self._deserialize_item(item) if item else None

    def query_items(
        self,
        pk: str,
        begins_with: str | None = None,
        scan_forward: bool = True,
        limit: int | None = None,
    ) -> list[dict]:
        values: dict = {":pk": {"S": pk}}
        if begins_with is not None:
            key_expr = "PK = :pk AND begins_with(SK, :sk)"
            values[":sk"] = {"S": begins_with}
        else:
            key_expr = "PK = :pk"
        kwargs: dict[str, Any] = {
            "TableName": self.table_name,
            "KeyConditionExpression": key_expr,
            "ExpressionAttributeValues": values,
            "ScanIndexForward": scan_forward,
        }
        if limit is not None:
            kwargs["Limit"] = limit
        response = self._call("query", **kwargs)
        return [self._deserialize_item(item) for item in response.get("Items", [])]

    def query_user_members(self, user_sub: str) -> list[dict]:
        response = self._call(
            "query",
            TableName=self.table_name,
            IndexName="GSI1",
            KeyConditionExpression="GSI1PK = :pk",
            ExpressionAttributeValues={":pk": {"S": f"USER#{user_sub}"}},
        )
        return [self._deserialize_item(item) for item in response.get("Items", [])]

    # ------------------------------------------------------------------ generic writes
    def put_item(
        self,
        item: dict,
        condition_expression: str | None = None,
        expression_names: dict | None = None,
    ) -> None:
        kwargs: dict[str, Any] = {
            "TableName": self.table_name,
            "Item": self._serialize_item(item),
        }
        if condition_expression:
            kwargs["ConditionExpression"] = condition_expression
        if expression_names:
            kwargs["ExpressionAttributeNames"] = expression_names
        self._call("put_item", **kwargs)

    def put_many_atomic(self, items: Iterable[dict]) -> None:
        items_list = list(items)
        if not items_list:
            return
        if len(items_list) > 100:
            raise ValueError("DynamoDB transaction supports at most 100 items")
        transact_items = [
            {
                "Put": {
                    "TableName": self.table_name,
                    "Item": self._serialize_item(item),
                }
            }
            for item in items_list
        ]
        self._call("transact_write_items", TransactItems=transact_items)

    def _update_op(
        self,
        pk: str,
        sk: str,
        update_expression: str,
        values: dict,
        condition_expression: str | None = None,
        expression_names: dict | None = None,
    ) -> dict:
        op: dict[str, Any] = {
            "TableName": self.table_name,
            "Key": _key_av(pk, sk),
            "UpdateExpression": update_expression,
            "ExpressionAttributeValues": self._serialize_values(values),
        }
        if condition_expression:
            op["ConditionExpression"] = condition_expression
        if expression_names:
            op["ExpressionAttributeNames"] = expression_names
        return op

    def _put_op(self, item: dict, condition_expression: str | None = None) -> dict:
        op: dict[str, Any] = {
            "TableName": self.table_name,
            "Item": self._serialize_item(item),
        }
        if condition_expression:
            op["ConditionExpression"] = condition_expression
        return op

    def _delete_op(self, pk: str, sk: str, condition_expression: str | None = None) -> dict:
        op: dict[str, Any] = {"TableName": self.table_name, "Key": _key_av(pk, sk)}
        if condition_expression:
            op["ConditionExpression"] = condition_expression
        return op

    def _transact(self, ops: list[tuple[str, dict]]) -> None:
        if not ops:
            return
        if len(ops) > 100:
            raise ValueError("DynamoDB transaction supports at most 100 items")
        transact_items = [{kind: payload} for kind, payload in ops]
        self._call("transact_write_items", TransactItems=transact_items)

    # ------------------------------------------------------------------ high-level atomic ops
    def create_exchange_atomic(self, scope: Scope, meta: dict, host_member: dict) -> None:
        assert_demo_partition(scope, meta["PK"])
        assert_demo_partition(scope, host_member["PK"])
        self._transact(
            [
                ("Put", self._put_op(meta, "attribute_not_exists(PK)")),
                ("Put", self._put_op(host_member, "attribute_not_exists(PK)")),
            ]
        )

    def add_member_atomic(self, scope: Scope, member: dict) -> None:
        assert_demo_partition(scope, member["PK"])
        pk, msk = meta_key(scope)
        self._transact(
            [
                ("Put", self._put_op(member, "attribute_not_exists(PK)")),
                (
                    "Update",
                    self._update_op(
                        pk,
                        msk,
                        "SET memberCount = memberCount + :one",
                        {":one": 1, ":open": "OPEN", ":max": MAX_MEMBERS},
                        condition_expression=(
                            "attribute_exists(PK) AND #status = :open AND memberCount < :max"
                        ),
                        expression_names={"#status": "status"},
                    ),
                ),
            ]
        )

    def remove_member_atomic(
        self,
        scope: Scope,
        member_sub: str,
        exclusion_pairs: Iterable[tuple[str, str]] = (),
    ) -> None:
        pk, msk = meta_key(scope)
        _, member_code = member_key(scope, member_sub)
        ops: list[tuple[str, dict]] = [
            ("Delete", self._delete_op(pk, member_code, "attribute_exists(PK)")),
            (
                "Update",
                self._update_op(
                    pk,
                    msk,
                    "SET memberCount = memberCount - :one",
                    {":one": 1, ":open": "OPEN", ":zero": 0},
                    condition_expression=(
                        "attribute_exists(PK) AND #status = :open AND memberCount > :zero"
                    ),
                    expression_names={"#status": "status"},
                ),
            ),
        ]
        for u, v in exclusion_pairs:
            epk, esk = excl_key(scope, u, v)
            assert_demo_partition(scope, epk)
            ops.append(("Delete", self._delete_op(epk, esk)))
        self._transact(ops)

    def update_rules_atomic(
        self,
        scope: Scope,
        ban_two_cycles: bool,
        excluded_years: list[int],
        add_exclusions: list[dict],
        remove_exclusions: list[tuple[str, str]],
    ) -> None:
        pk, msk = meta_key(scope)
        ops: list[tuple[str, dict]] = [
            (
                "Update",
                self._update_op(
                    pk,
                    msk,
                    "SET banTwoCycles = :ban, excludedYears = :years",
                    {":ban": ban_two_cycles, ":years": excluded_years, ":open": "OPEN"},
                    condition_expression="attribute_exists(PK) AND #status = :open",
                    expression_names={"#status": "status"},
                ),
            )
        ]
        for item in add_exclusions:
            assert_demo_partition(scope, item["PK"])
            ops.append(("Put", self._put_op(item, "attribute_not_exists(PK)")))
        for u, v in remove_exclusions:
            epk, esk = excl_key(scope, u, v)
            assert_demo_partition(scope, epk)
            ops.append(("Delete", self._delete_op(epk, esk)))
        self._transact(ops)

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
        pk, sk = member_key(scope, sub)
        assert_demo_partition(scope, pk)
        op = self._update_op(
            pk,
            sk,
            (
                "SET city = :city, wishlistItems = :items, shippingNote = :note, "
                "addressLine = :addr, updatedAt = :now"
            ),
            {
                ":city": city,
                ":items": wishlist_items,
                ":note": shipping_note,
                ":addr": address_line,
                ":now": updated_at,
            },
            condition_expression="attribute_exists(PK)",
        )
        op["ReturnValues"] = "ALL_NEW"
        response = self._call("update_item", **op)
        attrs = response.get("Attributes")
        return self._deserialize_item(attrs) if attrs else {}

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
        pk, msk = meta_key(scope)
        assert_demo_partition(scope, pk)
        ops: list[tuple[str, dict]] = [
            (
                "Update",
                self._update_op(
                    pk,
                    msk,
                    (
                        "SET #status = :drawn, drawVersion = :newV, boughtCount = :zero "
                        "REMOVE archivedAt"
                    ),
                    {
                        ":drawn": "DRAWN",
                        ":newV": new_version,
                        ":zero": 0,
                        ":open": "OPEN",
                        ":expectedV": expected_version,
                        ":n": active_count,
                    },
                    condition_expression=(
                        "attribute_exists(PK) AND #status = :open "
                        "AND drawVersion = :expectedV AND memberCount = :n"
                    ),
                    expression_names={"#status": "status"},
                ),
            )
        ]
        for giver, receiver in assignments.items():
            apk, ask = assign_key(scope, giver)
            assert_demo_partition(scope, apk)
            item = {
                "PK": apk,
                "SK": ask,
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
            ops.append(("Put", self._put_op(item, "attribute_not_exists(PK)")))
        assert_demo_partition(scope, audit_item["PK"])
        ops.append(("Put", self._put_op(audit_item, "attribute_not_exists(PK)")))
        self._transact(ops)

    def set_gift_bought_atomic(
        self,
        scope: Scope,
        giver_sub: str,
        new_value: bool,
        expected_old: bool,
        expected_version: int,
        updated_at: str,
    ) -> None:
        pk, msk = meta_key(scope)
        apk, ask = assign_key(scope, giver_sub)
        assert_demo_partition(scope, pk)
        assert_demo_partition(scope, apk)
        delta = 1 if new_value else -1
        self._transact(
            [
                (
                    "Update",
                    self._update_op(
                        apk,
                        ask,
                        "SET giftBought = :new, updatedAt = :now",
                        {":new": new_value, ":now": updated_at, ":old": expected_old},
                        condition_expression=(
                            "attribute_exists(PK) AND giftBought = :old"
                        ),
                    ),
                ),
                (
                    "Update",
                    self._update_op(
                        pk,
                        msk,
                        "SET boughtCount = boughtCount + :delta",
                        {":delta": delta, ":expectedV": expected_version},
                        condition_expression=(
                            "attribute_exists(PK) AND drawVersion = :expectedV"
                        ),
                    ),
                ),
            ]
        )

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
        pk, msk = meta_key(scope)
        assert_demo_partition(scope, pk)
        d_pk, d_sk = member_key(scope, dropped_sub)
        d_assign_pk, d_assign_sk = assign_key(scope, dropped_sub)
        ops: list[tuple[str, dict]] = [
            (
                "Update",
                self._update_op(
                    d_pk,
                    d_sk,
                    "SET #status = :dropped, updatedAt = :now",
                    {":dropped": "DROPPED", ":active": "ACTIVE", ":now": updated_at},
                    condition_expression=(
                        "attribute_exists(PK) AND #status = :active"
                    ),
                    expression_names={"#status": "status"},
                ),
            ),
            (
                "Update",
                self._update_op(
                    pk,
                    msk,
                    (
                        "SET memberCount = memberCount - :one, drawVersion = :newV, "
                        "boughtCount = :newBought"
                    ),
                    {
                        ":one": 1,
                        ":newV": new_version,
                        ":newBought": new_bought_count,
                        ":expectedV": expected_version,
                        ":activeCount": active_count,
                    },
                    condition_expression=(
                        "attribute_exists(PK) AND drawVersion = :expectedV "
                        "AND memberCount = :activeCount"
                    ),
                ),
            ),
            (
                "Delete",
                self._delete_op(d_assign_pk, d_assign_sk, "attribute_exists(PK)"),
            ),
        ]
        for giver in sorted(changed):
            apk, ask = assign_key(scope, giver)
            assert_demo_partition(scope, apk)
            ops.append(
                (
                    "Update",
                    self._update_op(
                        apk,
                        ask,
                        (
                            "SET receiverSub = :r, drawVersion = :newV, reassigned = :true, "
                            "giftBought = :false, updatedAt = :now"
                        ),
                        {
                            ":r": changed[giver],
                            ":newV": new_version,
                            ":true": True,
                            ":false": False,
                            ":now": updated_at,
                        },
                        condition_expression=(
                            "attribute_exists(PK) AND "
                            "(attribute_not_exists(giftBought) OR giftBought = :false)"
                        ),
                    ),
                )
            )
        assert_demo_partition(scope, audit_item["PK"])
        ops.append(("Put", self._put_op(audit_item, "attribute_not_exists(PK)")))
        self._transact(ops)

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
        pk, msk = meta_key(scope)
        assert_demo_partition(scope, pk)
        assert_demo_partition(scope, series_pk)
        ops: list[tuple[str, dict]] = []
        for giver, receiver in sorted(assignments.items()):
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
            ops.append(("Put", self._put_op(item)))
        for giver in sorted(set(stale_giver_subs)):
            ops.append(("Delete", self._delete_op(series_pk, hist_sk(year, giver))))
        ops.append(
            (
                "Update",
                self._update_op(
                    pk,
                    msk,
                    "SET archivedAt = :now",
                    {
                        ":now": archived_at,
                        ":drawn": "DRAWN",
                        ":expectedV": expected_version,
                    },
                    condition_expression=(
                        "attribute_exists(PK) AND #status = :drawn "
                        "AND drawVersion = :expectedV"
                    ),
                    expression_names={"#status": "status"},
                ),
            )
        )
        if audit_item is not None:
            assert_demo_partition(scope, audit_item["PK"])
            ops.append(("Put", self._put_op(audit_item, "attribute_not_exists(PK)")))
        self._transact(ops)
