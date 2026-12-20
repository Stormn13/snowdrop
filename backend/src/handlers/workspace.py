from __future__ import annotations

import secrets
import uuid
from datetime import datetime

from engine.feasibility import compute_analysis, hall_bottleneck
from engine.model import (
    HistoryPair,
    InvalidMatchingError,
    build_forbidden,
    validate_matching,
)
from engine.repair import repair_dropout
from engine.ryser import count_valid_draws
from engine.solver import solve_matching

from .errors import ApiError, conflict, forbidden, not_found, validation_error
from .store import (
    ConditionalFailure,
    DEMO_TTL_SECONDS,
    MAX_EXCLUSIONS,
    MAX_MEMBERS,
    MAX_WISHLIST_ITEMS,
    Scope,
    assign_key,
    audit_key,
    excl_sk,
    member_key,
    meta_key,
    member_sk,
)
from .util import iso_ts, is_valid_date, is_valid_safe_id

DEFAULT_AUDIT_LIMIT = 50
MAX_AUDIT_LIMIT = 100


# --------------------------------------------------------------------------- helpers
def _ttl_for(scope: Scope, now_dt: datetime) -> int | None:
    if scope.kind == "demo":
        return int(now_dt.timestamp()) + DEMO_TTL_SECONDS
    return None


def _blind_audit(item: dict) -> dict:
    return {
        "eventType": item.get("eventType"),
        "drawVersion": item.get("drawVersion"),
        "createdAt": item.get("createdAt"),
        "activeCount": item.get("activeCount"),
        "boughtCount": item.get("boughtCount"),
        "edgesFlipped": item.get("edgesFlipped", 0),
        "unaffectedCount": item.get("unaffectedCount", 0),
        "droppedCount": item.get("droppedCount", 0),
    }


def _load_meta(store, scope: Scope) -> dict:
    meta = store.get_item(*meta_key(scope))
    if not meta:
        raise not_found("Exchange not found.")
    return meta


def _load_members(store, scope: Scope) -> list[dict]:
    return store.query_items(scope.partition, begins_with="MEMBER#")


def _find_member(members: list[dict], sub: str) -> dict | None:
    for member in members:
        if member.get("sub") == sub:
            return member
    return None


def _active_members(members: list[dict]) -> list[dict]:
    return [m for m in members if m.get("status") == "ACTIVE"]


def _require_active_member(members: list[dict], sub: str) -> dict:
    member = _find_member(members, sub)
    if member is None or member.get("status") != "ACTIVE":
        raise forbidden("Not an active member of this exchange.")
    return member


def _is_host(meta: dict, member: dict, caller_sub: str) -> bool:
    return bool(member.get("isHost")) or meta.get("hostSub") == caller_sub


def _require_host(meta: dict, members: list[dict], caller_sub: str) -> dict:
    member = _require_active_member(members, caller_sub)
    if not _is_host(meta, member, caller_sub):
        raise forbidden("Only the host can perform this action.")
    return member


def _load_active_exclusions(store, scope: Scope, active_subs: set[str]) -> list[dict]:
    raw = store.query_items(scope.partition, begins_with="EXCL#")
    out = []
    for item in raw:
        u, v = item.get("fromSub"), item.get("toSub")
        if u in active_subs and v in active_subs and u != v:
            out.append({"fromSub": u, "toSub": v})
    out.sort(key=lambda e: (e["fromSub"], e["toSub"]))
    return out


def _load_history(store, scope: Scope, meta: dict) -> tuple[str, list[dict]]:
    series_pk = scope.series_partition(meta.get("seriesId"))
    items = store.query_items(series_pk, begins_with="HIST#")
    return series_pk, items


def _history_pairs(hist_items: list[dict]) -> list[HistoryPair]:
    pairs: list[HistoryPair] = []
    for item in hist_items:
        try:
            pairs.append((int(item["year"]), str(item["giverSub"]), str(item["receiverSub"])))
        except (KeyError, TypeError, ValueError):
            continue
    return pairs


def _past_years(hist_items: list[dict]) -> list[dict]:
    counts: dict[int, int] = {}
    for item in hist_items:
        try:
            year = int(item["year"])
        except (KeyError, TypeError, ValueError):
            continue
        counts[year] = counts.get(year, 0) + 1
    return [{"year": y, "pairCount": counts[y]} for y in sorted(counts, reverse=True)]


def _display_name(member: dict | None, sub: str) -> str:
    if member and member.get("displayName"):
        return str(member["displayName"])
    return sub


def _serialize_analysis(raw: dict, members_by_sub: dict[str, dict]) -> dict:
    def name(sub: str) -> str:
        return _display_name(members_by_sub.get(sub), sub)

    rule_damage = []
    for rule in raw.get("rule_damage", []):
        if rule["kind"] == "EXCLUSION":
            entry = {
                "kind": "EXCLUSION",
                "fromSub": rule["from_sub"],
                "toSub": rule["to_sub"],
                "fromName": name(rule["from_sub"]),
                "toName": name(rule["to_sub"]),
                "label": f"{name(rule['from_sub'])} -> {name(rule['to_sub'])}",
                "lostDraws": rule.get("lost_draws"),
            }
        else:
            entry = {
                "kind": "YEAR",
                "year": rule.get("year"),
                "label": f"Exclude {rule.get('year')}",
                "lostDraws": rule.get("lost_draws"),
            }
        rule_damage.append(entry)

    candidate_rules = []
    for cand in raw.get("candidate_rules", []):
        entry = {
            "fromSub": cand["from_sub"],
            "toSub": cand["to_sub"],
            "fromName": name(cand["from_sub"]),
            "toName": name(cand["to_sub"]),
            "lostDraws": cand.get("lost_draws"),
        }
        if "structural_score" in cand:
            entry["structuralScore"] = cand["structural_score"]
        candidate_rules.append(entry)

    restorable = []
    for rule in raw.get("restorable_by", []):
        entry = {
            "kind": rule["kind"],
            "lostDraws": None,
            "validDrawCount": rule.get("valid_draw_count"),
            "countMode": rule.get("count_mode"),
            "upperBound": rule.get("upper_bound", False),
        }
        if rule["kind"] == "EXCLUSION":
            entry.update(
                {
                    "fromSub": rule["from_sub"],
                    "toSub": rule["to_sub"],
                    "fromName": name(rule["from_sub"]),
                    "toName": name(rule["to_sub"]),
                    "label": f"{name(rule['from_sub'])} -> {name(rule['to_sub'])}",
                }
            )
        else:
            entry.update(
                {"year": rule.get("year"), "label": f"Exclude {rule.get('year')}"}
            )
        restorable.append(entry)

    bottleneck = None
    if raw.get("bottleneck"):
        b = raw["bottleneck"]
        bottleneck = {
            "violatingGivers": b.get("violating_givers"),
            "availableRecipients": b.get("available_recipients"),
            "message": b.get("message"),
        }

    return {
        "feasible": raw.get("feasible"),
        "countMode": raw.get("count_mode"),
        "validDrawCount": raw.get("valid_draw_count"),
        "upperBound": raw.get("upper_bound", False),
        "bottleneck": bottleneck,
        "forcedPairCount": raw.get("forced_pair_count", 0),
        "deadEdgeCount": raw.get("dead_edge_count", 0),
        "decompositionMode": raw.get("decomposition_mode"),
        "ruleDamage": rule_damage,
        "ruleDamageMode": raw.get("rule_damage_mode"),
        "candidateRules": candidate_rules,
        "rankingMode": raw.get("ranking_mode"),
        "restorableBy": restorable,
    }


def _year_option_damage(
    subs: list[str],
    manual: list[tuple[str, str]],
    history: list[HistoryPair],
    excluded_years: list[int],
    ban_two_cycles: bool,
    past_years: list[dict],
    raw: dict,
) -> list[dict]:
    current_count = raw.get("valid_draw_count")
    excluded = set(excluded_years)
    out: list[dict] = []
    for item in past_years:
        year = item["year"]
        if year in excluded:
            continue
        forbidden_with = build_forbidden(subs, manual, history, sorted(excluded | {year}))
        outcome = count_valid_draws(subs, forbidden_with, ban_two_cycles)
        lost = None
        if current_count is not None and outcome.count is not None:
            lost = current_count - outcome.count
        out.append(
            {
                "year": year,
                "lostDraws": lost,
                "countMode": outcome.count_mode,
                "upperBound": outcome.upper_bound,
            }
        )
    return out


def _public_member(member: dict) -> dict:
    return {
        "sub": member.get("sub"),
        "displayName": member.get("displayName", ""),
        "city": member.get("city", ""),
        "isHost": bool(member.get("isHost")),
        "status": member.get("status", "ACTIVE"),
    }


def build_exchange_view(
    store, scope: Scope, caller_sub: str, now_dt: datetime
) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    active = _active_members(members)
    active_subs = [m["sub"] for m in active]
    active_set = set(active_subs)
    caller = _find_member(members, caller_sub)
    if caller is None or caller.get("status") != "ACTIVE":
        raise forbidden("Not a member of this exchange.")
    exclusions = _load_active_exclusions(store, scope, active_set)
    _, hist_items = _load_history(store, scope, meta)
    history = _history_pairs(hist_items)
    past_years = _past_years(hist_items)
    is_host = _is_host(meta, caller, caller_sub)
    members_by_sub = {m["sub"]: m for m in active}

    analysis = None
    if is_host and meta.get("status") == "OPEN":
        manual = [(e["fromSub"], e["toSub"]) for e in exclusions]
        excluded_years = [int(y) for y in meta.get("excludedYears", [])]
        ban = bool(meta.get("banTwoCycles", False))
        raw = compute_analysis(
            active_subs,
            manual_exclusions=manual,
            history_pairs=history,
            excluded_years=excluded_years,
            ban_two_cycles=ban,
        )
        analysis = _serialize_analysis(raw, members_by_sub)
        analysis["yearOptionDamage"] = _year_option_damage(
            active_subs,
            manual,
            history,
            excluded_years,
            ban,
            past_years,
            raw,
        )

    exclusion_view = [
        {
            "fromSub": e["fromSub"],
            "toSub": e["toSub"],
            "fromName": _display_name(members_by_sub.get(e["fromSub"]), e["fromSub"]),
            "toName": _display_name(members_by_sub.get(e["toSub"]), e["toSub"]),
        }
        for e in exclusions
    ]

    return {
        "mode": scope.kind,
        "exchangeId": scope.id,
        "name": meta.get("name", ""),
        "budgetInr": meta.get("budgetInr", 0),
        "shipByDate": meta.get("shipByDate", ""),
        "currency": meta.get("currency", "INR"),
        "status": meta.get("status", "OPEN"),
        "drawVersion": int(meta.get("drawVersion", 0)),
        "banTwoCycles": bool(meta.get("banTwoCycles", False)),
        "excludedYears": [int(y) for y in meta.get("excludedYears", [])],
        "seriesId": meta.get("seriesId"),
        "memberCount": int(meta.get("memberCount", len(active))),
        "boughtCount": int(meta.get("boughtCount", 0)),
        "isHost": is_host,
        "mySub": caller_sub,
        "members": [_public_member(m) for m in members],
        "exclusions": exclusion_view,
        "pastYears": past_years,
        "myWishlist": {
            "city": caller.get("city", ""),
            "wishlistItems": caller.get("wishlistItems", []),
            "shippingNote": caller.get("shippingNote", ""),
            "addressLine": caller.get("addressLine", ""),
        },
        "analysis": analysis,
    }


# --------------------------------------------------------------------------- exchanges
def _validate_name(value: object, field: str = "name") -> str:
    if not isinstance(value, str) or not value.strip():
        raise validation_error(f"{field} is required.")
    cleaned = value.strip()
    if len(cleaned) > 80:
        raise validation_error(f"{field} must be 80 characters or fewer.")
    return cleaned


def create_exchange(store, caller: dict, body: dict, now_dt: datetime) -> dict:
    name = _validate_name(body.get("name"))
    budget = body.get("budgetInr")
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0 or budget > 10_000_000:
        raise validation_error("budgetInr must be a non-negative integer.")
    ship_by = body.get("shipByDate")
    if not is_valid_date(ship_by):
        raise validation_error("shipByDate must be a valid YYYY-MM-DD date.")
    ban = body.get("banTwoCycles", False)
    if not isinstance(ban, bool):
        raise validation_error("banTwoCycles must be a boolean.")
    series_input = body.get("seriesId")
    if series_input is not None and not is_valid_safe_id(series_input):
        raise validation_error("seriesId must be 1-64 letters, digits, underscores or dashes.")

    display_name = body.get("displayName")
    if display_name is None:
        default_name = caller.get("displayName") or (caller.get("email") or "").split("@")[0]
        display_name = default_name or "Host"
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name.strip()) > 60:
        raise validation_error("displayName must be 1-60 characters.")
    city = body.get("city", "")
    if not isinstance(city, str) or len(city.strip()) > 60:
        raise validation_error("city must be 60 characters or fewer.")

    exchange_id = uuid.uuid4().hex
    scope = Scope("real", exchange_id)
    series_id = series_input or exchange_id
    now_iso = iso_ts(now_dt)
    pk = scope.partition
    sub = caller["sub"]

    meta = {
        "PK": pk,
        "SK": "META",
        "entity": "META",
        "exchangeId": exchange_id,
        "name": name,
        "hostSub": sub,
        "seriesId": series_id,
        "budgetInr": budget,
        "shipByDate": ship_by,
        "currency": "INR",
        "status": "OPEN",
        "drawVersion": 0,
        "banTwoCycles": ban,
        "excludedYears": [],
        "memberCount": 1,
        "boughtCount": 0,
        "createdAt": now_iso,
    }
    host_member = {
        "PK": pk,
        "SK": member_sk(sub),
        "entity": "MEMBER",
        "exchangeId": exchange_id,
        "sub": sub,
        "displayName": display_name.strip(),
        "city": city.strip(),
        "isHost": True,
        "status": "ACTIVE",
        "joinedAt": now_iso,
        "wishlistItems": [],
        "shippingNote": "",
        "addressLine": "",
        "updatedAt": now_iso,
        "GSI1PK": f"USER#{sub}",
        "GSI1SK": f"EX#{exchange_id}",
    }
    store.create_exchange_atomic(scope, meta, host_member)
    return build_exchange_view(store, scope, sub, now_dt)


def join_exchange(store, scope: Scope, caller: dict, body: dict, now_dt: datetime) -> dict:
    meta = _load_meta(store, scope)
    if meta.get("status") != "OPEN":
        raise conflict("NOT_JOINABLE", "This exchange is no longer accepting members.")
    members = _load_members(store, scope)
    existing = _find_member(members, caller["sub"])
    if existing is not None and existing.get("status") == "ACTIVE":
        raise conflict("ALREADY_MEMBER", "You are already a member of this exchange.")
    active = _active_members(members)
    if len(active) >= MAX_MEMBERS:
        raise ApiError(400, "LIMIT_EXCEEDED", f"Exchanges are limited to {MAX_MEMBERS} members.")

    display_name = body.get("displayName")
    if display_name is None:
        default_name = caller.get("displayName") or (caller.get("email") or "").split("@")[0]
        display_name = default_name or "Member"
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name.strip()) > 60:
        raise validation_error("displayName must be 1-60 characters.")
    city = body.get("city", "")
    if not isinstance(city, str) or len(city.strip()) > 60:
        raise validation_error("city must be 60 characters or fewer.")

    now_iso = iso_ts(now_dt)
    member = {
        "PK": scope.partition,
        "SK": member_sk(caller["sub"]),
        "entity": "MEMBER",
        "exchangeId": scope.id,
        "sub": caller["sub"],
        "displayName": display_name.strip(),
        "city": city.strip(),
        "isHost": False,
        "status": "ACTIVE",
        "joinedAt": now_iso,
        "wishlistItems": [],
        "shippingNote": "",
        "addressLine": "",
        "updatedAt": now_iso,
        "GSI1PK": f"USER#{caller['sub']}",
        "GSI1SK": f"EX#{scope.id}",
    }
    try:
        store.add_member_atomic(scope, member)
    except ConditionalFailure:
        current = store.get_item(*meta_key(scope))
        if not current:
            raise not_found("Exchange not found.")
        if current.get("status") != "OPEN":
            raise conflict("NOT_JOINABLE", "This exchange is no longer accepting members.")
        members_now = _load_members(store, scope)
        if _find_member(members_now, caller["sub"]) is not None:
            raise conflict("ALREADY_MEMBER", "You are already a member of this exchange.")
        raise conflict("STALE_STATE", "Exchange changed while joining. Refresh and retry.")
    return build_exchange_view(store, scope, caller["sub"], now_dt)


def get_exchange(store, scope: Scope, caller_sub: str, now_dt: datetime) -> dict:
    return build_exchange_view(store, scope, caller_sub, now_dt)


def remove_member(
    store, scope: Scope, caller_sub: str, target_sub: str, now_dt: datetime
) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    caller = _require_active_member(members, caller_sub)
    if meta.get("status") != "OPEN":
        raise conflict("ROSTER_LOCKED", "Roster is locked after the draw.")
    if target_sub == meta.get("hostSub"):
        raise ApiError(403, "HOST_CANNOT_LEAVE", "The host cannot leave the exchange.")
    target = _find_member(members, target_sub)
    if target is None or target.get("status") != "ACTIVE":
        raise ApiError(404, "MEMBER_NOT_FOUND", "Member not found.")
    if caller_sub != target_sub and not _is_host(meta, caller, caller_sub):
        raise forbidden("Only the host can remove another member.")

    raw_excl = store.query_items(scope.partition, begins_with="EXCL#")
    pairs = [
        (item.get("fromSub"), item.get("toSub"))
        for item in raw_excl
        if target_sub in (item.get("fromSub"), item.get("toSub"))
    ]
    try:
        store.remove_member_atomic(scope, target_sub, pairs)
    except ConditionalFailure:
        current = store.get_item(*meta_key(scope))
        if current and current.get("status") != "OPEN":
            raise conflict("ROSTER_LOCKED", "Roster is locked after the draw.")
        raise conflict("STALE_STATE", "Exchange changed while updating the roster. Refresh and retry.")
    return {"ok": True}


# --------------------------------------------------------------------------- rules
def _clean_pairs(value: object, active_set: set[str], field: str) -> list[tuple[str, str]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise validation_error(f"{field} must be a list.")
    out: list[tuple[str, str]] = []
    for entry in value:
        if not isinstance(entry, dict):
            raise validation_error(f"{field} entries must be objects with fromSub and toSub.")
        u, v = entry.get("fromSub"), entry.get("toSub")
        if not isinstance(u, str) or not isinstance(v, str):
            raise validation_error(f"{field} entries require string fromSub and toSub.")
        if u == v:
            raise validation_error("An exclusion pair must reference two different members.")
        if u not in active_set or v not in active_set:
            raise validation_error("Exclusion members must be active members of this exchange.")
        out.append((u, v))
    return out


def update_rules(
    store, scope: Scope, caller_sub: str, body: dict, now_dt: datetime
) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    _require_host(meta, members, caller_sub)
    if meta.get("status") != "OPEN":
        raise conflict("RULES_LOCKED", "Rules can only be changed before the draw.")

    active = _active_members(members)
    active_set = {m["sub"] for m in active}
    raw_excl = store.query_items(scope.partition, begins_with="EXCL#")
    existing_pairs = {
        (item.get("fromSub"), item.get("toSub"))
        for item in raw_excl
        if item.get("fromSub") in active_set and item.get("toSub") in active_set
    }
    adds = _clean_pairs(body.get("addExclusions"), active_set, "addExclusions")
    removes = _clean_pairs(body.get("removeExclusions"), active_set, "removeExclusions")

    new_pairs = (existing_pairs | set(adds)) - set(removes)
    if len(new_pairs) > MAX_EXCLUSIONS:
        raise ApiError(400, "LIMIT_EXCEEDED", f"At most {MAX_EXCLUSIONS} exclusion rules are allowed.")

    ban = body.get("banTwoCycles", meta.get("banTwoCycles", False))
    if not isinstance(ban, bool):
        raise validation_error("banTwoCycles must be a boolean.")

    excluded_years_raw = body.get("excludedYears", meta.get("excludedYears", []))
    if not isinstance(excluded_years_raw, list):
        raise validation_error("excludedYears must be a list of years.")
    _, hist_items = _load_history(store, scope, meta)
    available_years = {int(item["year"]) for item in hist_items if "year" in item}
    excluded_years: list[int] = []
    for year in excluded_years_raw:
        if isinstance(year, bool) or not isinstance(year, int):
            raise validation_error("excludedYears must contain integers.")
        if year not in available_years:
            raise validation_error(f"Year {year} has no archived history in this series.")
        if year not in excluded_years:
            excluded_years.append(year)
    excluded_years.sort()

    now_iso = iso_ts(now_dt)
    ttl = _ttl_for(scope, now_dt)
    add_items: list[dict] = []
    for u, v in sorted(new_pairs - existing_pairs):
        item = {
            "PK": scope.partition,
            "SK": excl_sk(u, v),
            "entity": "EXCL",
            "fromSub": u,
            "toSub": v,
            "createdAt": now_iso,
        }
        if ttl is not None:
            item["ttl"] = ttl
        add_items.append(item)
    remove_pairs = sorted(existing_pairs - new_pairs)

    try:
        store.update_rules_atomic(scope, ban, excluded_years, add_items, remove_pairs)
    except ConditionalFailure:
        current = store.get_item(*meta_key(scope))
        if not current:
            raise not_found("Exchange not found.")
        if current.get("status") != "OPEN":
            raise conflict("RULES_LOCKED", "Rules can only be changed before the draw.")
        raise conflict("STALE_STATE", "Exchange changed while updating rules. Refresh and retry.")
    return build_exchange_view(store, scope, caller_sub, now_dt)


# --------------------------------------------------------------------------- wishlist
def _clean_wishlist_items(value: object) -> list[dict]:
    if not isinstance(value, list):
        raise validation_error("wishlistItems must be a list.")
    if len(value) > MAX_WISHLIST_ITEMS:
        raise ApiError(400, "LIMIT_EXCEEDED", f"At most {MAX_WISHLIST_ITEMS} wishlist items are allowed.")
    cleaned: list[dict] = []
    for entry in value:
        if not isinstance(entry, dict):
            raise validation_error("Each wishlist item must be an object.")
        title = entry.get("title")
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 120:
            raise validation_error("Wishlist item title must be 1-120 characters.")
        item: dict = {"title": title.strip()}
        if "priceInr" in entry and entry["priceInr"] is not None:
            price = entry["priceInr"]
            if isinstance(price, bool) or not isinstance(price, int) or price < 0 or price > 10_000_000:
                raise validation_error("Wishlist item priceInr must be a non-negative integer.")
            item["priceInr"] = price
        if "link" in entry and entry["link"] not in (None, ""):
            link = entry["link"]
            if not isinstance(link, str) or len(link) > 300:
                raise validation_error("Wishlist item link must be 300 characters or fewer.")
            item["link"] = link
        cleaned.append(item)
    return cleaned


def update_wishlist(
    store, scope: Scope, caller_sub: str, body: dict, now_dt: datetime
) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    caller = _require_active_member(members, caller_sub)

    items = _clean_wishlist_items(body.get("wishlistItems", []))
    city = body.get("city", caller.get("city", ""))
    if not isinstance(city, str) or len(city.strip()) > 60:
        raise validation_error("city must be 60 characters or fewer.")
    shipping_note = body.get("shippingNote", caller.get("shippingNote", ""))
    if not isinstance(shipping_note, str) or len(shipping_note) > 500:
        raise validation_error("shippingNote must be 500 characters or fewer.")
    address_line = body.get("addressLine", caller.get("addressLine", ""))
    if not isinstance(address_line, str) or len(address_line) > 300:
        raise validation_error("addressLine must be 300 characters or fewer.")

    now_iso = iso_ts(now_dt)
    try:
        updated = store.set_member_wishlist(
            scope,
            caller_sub,
            city.strip(),
            items,
            shipping_note.strip(),
            address_line.strip(),
            now_iso,
        )
    except ConditionalFailure:
        raise conflict("STALE_STATE", "Member record changed. Refresh and retry.")
    return {
        "myWishlist": {
            "city": updated.get("city", city.strip()),
            "wishlistItems": updated.get("wishlistItems", items),
            "shippingNote": updated.get("shippingNote", shipping_note.strip()),
            "addressLine": updated.get("addressLine", address_line.strip()),
        }
    }


# --------------------------------------------------------------------------- draw
def _forbidden_for_exchange(store, scope: Scope, meta: dict, active_subs: list[str]):
    exclusions = _load_active_exclusions(store, scope, set(active_subs))
    manual = [(e["fromSub"], e["toSub"]) for e in exclusions]
    _, hist_items = _load_history(store, scope, meta)
    history = _history_pairs(hist_items)
    excluded_years = [int(y) for y in meta.get("excludedYears", [])]
    forbidden = build_forbidden(active_subs, manual, history, excluded_years)
    return forbidden, manual, history


def _bottleneck_dict(bottleneck) -> dict:
    return {
        "violatingGivers": bottleneck.violating_givers,
        "availableRecipients": bottleneck.available_recipients,
        "message": bottleneck.message,
    }


def draw(store, scope: Scope, caller_sub: str, now_dt: datetime) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    _require_host(meta, members, caller_sub)
    if meta.get("status") != "OPEN":
        raise conflict("ALREADY_DRAWN", "The draw has already been performed.")

    active = _active_members(members)
    active_subs = [m["sub"] for m in active]
    n = len(active_subs)
    if n < 3:
        raise ApiError(
            422,
            "IMPOSSIBLE_DRAW",
            "At least 3 active members are required for a valid draw.",
            {
                "bottleneck": {
                    "violatingGivers": n,
                    "availableRecipients": max(n - 1, 0),
                    "message": "At least 3 active members are required for a valid draw.",
                },
                "restorableBy": [],
            },
        )

    forbidden, _, _ = _forbidden_for_exchange(store, scope, meta, active_subs)
    ban = bool(meta.get("banTwoCycles", False))
    solved = solve_matching(active_subs, forbidden, ban_two_cycles=ban)
    if solved.status == "INFEASIBLE":
        hall = hall_bottleneck(active_subs, forbidden)
        if hall is None:
            message = (
                "No valid draw exists: every valid bijection contains a mutual swap "
                "(2-cycle). Disable the no-mutual-swaps rule or change exclusions."
            )
            bottleneck = {
                "violatingGivers": None,
                "availableRecipients": None,
                "message": message,
            }
        else:
            bottleneck = _bottleneck_dict(hall)
        raise ApiError(
            422,
            "IMPOSSIBLE_DRAW",
            "No valid draw exists with the current rules.",
            {"bottleneck": bottleneck, "restorableBy": []},
        )
    if solved.status == "SEARCH_LIMIT":
        raise ApiError(
            422,
            "SEARCH_LIMIT_REACHED",
            "Could not find a valid draw within the search limit. Try disabling no-mutual-swaps or adjusting exclusions.",
        )

    matching = solved.matching
    try:
        validate_matching(active_subs, forbidden, matching, ban_two_cycles=ban)
    except InvalidMatchingError:
        raise ApiError(500, "INTERNAL_ERROR", "Generated draw failed validation.")

    expected_version = int(meta.get("drawVersion", 0))
    new_version = expected_version + 1
    now_iso = iso_ts(now_dt)
    ttl = _ttl_for(scope, now_dt)
    event_id = secrets.token_hex(4)
    audit_pk, audit_key_sk = audit_key(scope, now_iso, event_id)
    audit_item = {
        "PK": audit_pk,
        "SK": audit_key_sk,
        "entity": "AUDIT",
        "eventType": "DRAW",
        "drawVersion": new_version,
        "createdAt": now_iso,
        "activeCount": n,
        "boughtCount": 0,
        "edgesFlipped": 0,
        "unaffectedCount": n,
        "droppedCount": 0,
    }
    if ttl is not None:
        audit_item["ttl"] = ttl

    try:
        store.draw_atomic(
            scope,
            matching,
            new_version,
            expected_version,
            n,
            audit_item,
            now_iso,
            ttl,
        )
    except ConditionalFailure:
        current = store.get_item(*meta_key(scope))
        if current and current.get("status") == "DRAWN":
            raise conflict("ALREADY_DRAWN", "The draw has already been performed.")
        raise conflict("STALE_STATE", "Exchange changed during the draw. Refresh and retry.")

    return {"audit": _blind_audit(audit_item), "drawVersion": new_version}


# --------------------------------------------------------------------------- my match / bought
def my_match(store, scope: Scope, caller_sub: str, now_dt: datetime) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    _require_active_member(members, caller_sub)
    assignment = store.get_item(*assign_key(scope, caller_sub))
    if not assignment:
        raise ApiError(404, "NO_ASSIGNMENT", "No match is available yet.")
    receiver_sub = assignment.get("receiverSub")
    receiver = store.get_item(*member_key(scope, receiver_sub)) if receiver_sub else None
    if receiver is None or receiver.get("status") != "ACTIVE":
        raise ApiError(404, "NO_ASSIGNMENT", "Match receiver is no longer active.")
    return {
        "exchangeName": meta.get("name", ""),
        "budgetInr": meta.get("budgetInr", 0),
        "shipByDate": meta.get("shipByDate", ""),
        "match": {
            "receiverDisplayName": receiver.get("displayName", ""),
            "receiverCity": receiver.get("city", ""),
            "wishlistItems": receiver.get("wishlistItems", []),
            "shippingNote": receiver.get("shippingNote", ""),
            "addressLine": receiver.get("addressLine", ""),
            "giftBought": bool(assignment.get("giftBought", False)),
            "reassigned": bool(assignment.get("reassigned", False)),
            "drawVersion": int(assignment.get("drawVersion", 0)),
        },
    }


def set_gift_bought(
    store, scope: Scope, caller_sub: str, body: dict, now_dt: datetime
) -> dict:
    bought = body.get("bought")
    if not isinstance(bought, bool):
        raise validation_error("bought must be a boolean.")
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    _require_active_member(members, caller_sub)
    assignment = store.get_item(*assign_key(scope, caller_sub))
    if not assignment:
        raise ApiError(404, "NOT_DRAWN", "No assignment exists yet.")
    expected_old = bool(assignment.get("giftBought", False))
    if bought == expected_old:
        return {
            "giftBought": bought,
            "boughtCount": int(meta.get("boughtCount", 0)),
        }
    expected_version = int(meta.get("drawVersion", 0))
    old_count = int(meta.get("boughtCount", 0))
    try:
        store.set_gift_bought_atomic(
            scope, caller_sub, bought, expected_old, expected_version, iso_ts(now_dt)
        )
    except ConditionalFailure:
        raise conflict("STALE_STATE", "Assignment changed concurrently. Refresh and retry.")
    return {
        "giftBought": bought,
        "boughtCount": old_count + (1 if bought else -1),
    }


# --------------------------------------------------------------------------- dropout
def dropout(
    store, scope: Scope, caller_sub: str, body: dict, now_dt: datetime
) -> dict:
    member_sub = body.get("memberSub")
    if not isinstance(member_sub, str) or not member_sub:
        raise validation_error("memberSub is required.")
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    _require_host(meta, members, caller_sub)
    if member_sub == meta.get("hostSub"):
        raise ApiError(403, "HOST_CANNOT_BE_DROPPED", "The host cannot be marked dropped out.")
    if meta.get("status") != "DRAWN":
        raise conflict("NOT_DRAWN", "The draw has not been performed yet.")
    active = _active_members(members)
    active_subs = [m["sub"] for m in active]
    if member_sub not in active_subs:
        raise ApiError(404, "MEMBER_NOT_FOUND", "Member not found or already dropped.")

    assignments_items = store.query_items(scope.partition, begins_with="ASSIGN#")
    matching: dict[str, str] = {}
    locked: set[str] = set()
    d_assignment: dict | None = None
    for item in assignments_items:
        giver = item.get("giverSub")
        receiver = item.get("receiverSub")
        if not giver or not receiver:
            continue
        matching[giver] = receiver
        if item.get("giftBought") is True:
            locked.add(giver)
        if giver == member_sub:
            d_assignment = item
    if (
        d_assignment is None
        or set(matching.keys()) != set(active_subs)
        or set(matching.values()) != set(active_subs)
    ):
        raise conflict("STALE_STATE", "Assignment data is inconsistent. Refresh and retry.")

    forbidden, _, _ = _forbidden_for_exchange(store, scope, meta, active_subs)
    ban = bool(meta.get("banTwoCycles", False))
    try:
        result = repair_dropout(
            active_subs,
            forbidden,
            matching,
            member_sub,
            locked_givers=locked,
            ban_two_cycles=ban,
        )
    except InvalidMatchingError:
        raise conflict("STALE_STATE", "Assignment data is inconsistent. Refresh and retry.")

    if result.status == "MANUAL_HOST_RESET_REQUIRED":
        if result.reason == "LOCKED_EDGES_BLOCKING" or result.locked_edges_blocking:
            message = (
                "A safe repair is blocked by locked (gift-bought) assignments. "
                "No gifts were changed; a manual host reset is required."
            )
        elif result.reason == "TWO_CYCLE_BLOCKED":
            message = (
                "A repair satisfying the no-mutual-swaps rule could not be found. "
                "No assignments were changed; a manual host reset is required."
            )
        else:
            message = (
                "No valid repair path exists under the current rules. "
                "No assignments were changed; a manual host reset is required."
            )
        raise ApiError(
            422,
            "MANUAL_HOST_RESET_REQUIRED",
            message,
            {
                "lockedEdgesBlocking": bool(result.locked_edges_blocking),
                "reason": result.reason,
            },
        )

    new_matching = result.new_matching or {}
    changed = {
        giver: new_matching[giver]
        for giver in result.changed_givers
        if giver in new_matching and giver != member_sub
    }
    dropped_had_bought = bool(d_assignment.get("giftBought", False))
    old_bought = int(meta.get("boughtCount", 0))
    new_bought = max(old_bought - (1 if dropped_had_bought else 0), 0)
    expected_version = int(meta.get("drawVersion", 0))
    new_version = expected_version + 1
    now_iso = iso_ts(now_dt)
    ttl = _ttl_for(scope, now_dt)
    event_id = secrets.token_hex(4)
    audit_pk, audit_key_sk = audit_key(scope, now_iso, event_id)
    audit_item = {
        "PK": audit_pk,
        "SK": audit_key_sk,
        "entity": "AUDIT",
        "eventType": "REPAIR",
        "drawVersion": new_version,
        "createdAt": now_iso,
        "activeCount": len(active_subs) - 1,
        "boughtCount": new_bought,
        "edgesFlipped": result.edges_flipped,
        "unaffectedCount": result.unaffected_count,
        "droppedCount": 1,
    }
    if ttl is not None:
        audit_item["ttl"] = ttl

    try:
        store.repair_atomic(
            scope,
            member_sub,
            changed,
            new_version,
            expected_version,
            len(active_subs),
            new_bought,
            audit_item,
            now_iso,
        )
    except ConditionalFailure:
        raise conflict("STALE_STATE", "Exchange changed during repair. Refresh and retry.")

    return {
        "result": "REPAIRED",
        "edgesFlipped": result.edges_flipped,
        "unaffectedCount": result.unaffected_count,
        "droppedCount": 1,
        "drawVersion": new_version,
        "audit": _blind_audit(audit_item),
    }


# --------------------------------------------------------------------------- archive / audit
def archive(
    store, scope: Scope, caller_sub: str, body: dict, now_dt: datetime
) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    _require_host(meta, members, caller_sub)
    if meta.get("status") != "DRAWN":
        raise conflict("NOT_DRAWN", "The draw has not been performed yet.")
    year = body.get("year")
    if isinstance(year, bool) or not isinstance(year, int) or year < 2000 or year > 2100:
        raise validation_error("year must be an integer between 2000 and 2100.")

    active_subs = [m["sub"] for m in _active_members(members)]
    assignments_items = store.query_items(scope.partition, begins_with="ASSIGN#")
    assignments = {
        item.get("giverSub"): item.get("receiverSub")
        for item in assignments_items
        if item.get("giverSub") and item.get("receiverSub")
    }
    if set(assignments.keys()) != set(active_subs) or set(assignments.values()) != set(active_subs):
        raise conflict("STALE_STATE", "Assignment data is inconsistent. Refresh and retry.")

    now_iso = iso_ts(now_dt)
    ttl = _ttl_for(scope, now_dt)
    series_pk = scope.series_partition(meta.get("seriesId"))
    existing_year = store.query_items(series_pk, begins_with=f"HIST#{year}#")
    stale = [
        item.get("giverSub")
        for item in existing_year
        if item.get("giverSub") and item.get("giverSub") not in assignments
    ]

    event_id = secrets.token_hex(4)
    audit_pk, audit_key_sk = audit_key(scope, now_iso, event_id)
    audit_item = {
        "PK": audit_pk,
        "SK": audit_key_sk,
        "entity": "AUDIT",
        "eventType": "ARCHIVE",
        "drawVersion": int(meta.get("drawVersion", 0)),
        "createdAt": now_iso,
        "activeCount": len(active_subs),
        "boughtCount": int(meta.get("boughtCount", 0)),
        "edgesFlipped": 0,
        "unaffectedCount": len(active_subs),
        "droppedCount": 0,
    }
    if ttl is not None:
        audit_item["ttl"] = ttl

    try:
        store.archive_atomic(
            scope,
            series_pk,
            year,
            assignments,
            int(meta.get("drawVersion", 0)),
            now_iso,
            stale_giver_subs=stale,
            audit_item=audit_item,
            ttl=ttl,
        )
    except ConditionalFailure:
        raise conflict("STALE_STATE", "Exchange changed during archive. Refresh and retry.")
    return {"year": year, "pairCount": len(assignments), "archivedAt": now_iso}


def audit_feed(
    store, scope: Scope, caller_sub: str, limit_param: object, now_dt: datetime
) -> dict:
    meta = _load_meta(store, scope)
    members = _load_members(store, scope)
    _require_active_member(members, caller_sub)
    limit = DEFAULT_AUDIT_LIMIT
    if limit_param not in (None, ""):
        try:
            limit = int(limit_param)
        except (TypeError, ValueError):
            raise validation_error("limit must be an integer.")
        if limit < 1 or limit > MAX_AUDIT_LIMIT:
            raise validation_error(f"limit must be between 1 and {MAX_AUDIT_LIMIT}.")
    items = store.query_items(
        scope.partition, begins_with="AUDIT#", scan_forward=False, limit=limit
    )
    return {"events": [_blind_audit(item) for item in items]}


# --------------------------------------------------------------------------- my rooms
def my_rooms(store, caller: dict, now_dt: datetime) -> dict:
    member_items = store.query_user_members(caller["sub"])
    rooms: list[dict] = []
    for member in member_items:
        exchange_id = member.get("exchangeId")
        if not exchange_id:
            pk = member.get("PK", "")
            if isinstance(pk, str) and pk.startswith("EX#"):
                exchange_id = pk[3:]
        if not exchange_id:
            continue
        meta = store.get_item(f"EX#{exchange_id}", "META")
        if not meta:
            continue
        rooms.append(
            {
                "exchangeId": exchange_id,
                "name": meta.get("name", ""),
                "status": meta.get("status", "OPEN"),
                "memberCount": int(meta.get("memberCount", 0)),
                "boughtCount": int(meta.get("boughtCount", 0)),
                "isHost": bool(member.get("isHost")) or meta.get("hostSub") == caller["sub"],
                "createdAt": meta.get("createdAt", ""),
            }
        )
    rooms.sort(key=lambda r: r.get("createdAt", ""), reverse=True)
    return {
        "sub": caller["sub"],
        "email": caller.get("email", ""),
        "rooms": rooms,
    }
