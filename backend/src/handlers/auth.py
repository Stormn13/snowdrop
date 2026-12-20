from __future__ import annotations

from .errors import ApiError, forbidden


def get_headers(event: dict) -> dict[str, str]:
    headers = event.get("headers") or {}
    return {str(k).lower(): v for k, v in headers.items() if v is not None}


def jwt_claims(event: dict) -> dict:
    claims = (
        (event.get("requestContext") or {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
    )
    if not isinstance(claims, dict) or not claims.get("sub"):
        raise ApiError(401, "UNAUTHENTICATED", "Missing or invalid authentication token.")
    return claims


def real_caller(event: dict) -> dict:
    claims = jwt_claims(event)
    sub = str(claims["sub"])
    email = str(claims.get("email") or "")
    return {"sub": sub, "email": email, "displayName": claims.get("name") or ""}


def demo_caller(event: dict) -> str:
    headers = get_headers(event)
    persona = headers.get("x-demo-persona")
    if not persona or not isinstance(persona, str):
        raise forbidden("X-Demo-Persona header is required for demo requests.")
    return persona


def guard_demo_input(body: object, query: dict | None) -> None:
    """Reject any attempt to address real-mode keys from demo routes."""
    containers = [c for c in (body, query) if isinstance(c, dict)]
    risky_keys = {"exchangeId", "seriesId", "scope", "pk", "PK"}
    for container in containers:
        for key, value in container.items():
            if key in risky_keys and value not in (None, ""):
                raise ApiError(
                    403,
                    "DEMO_SCOPE_VIOLATION",
                    "Demo endpoints may only access sandbox data.",
                )
            if isinstance(value, str) and (
                value.startswith("EX#")
                or value.startswith("SERIES#")
                or value.startswith("DEMO_SERIES#")
            ):
                raise ApiError(
                    403,
                    "DEMO_SCOPE_VIOLATION",
                    "Demo endpoints may only access sandbox data.",
                )
