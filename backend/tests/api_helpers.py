from __future__ import annotations

import json
from datetime import datetime, timezone

from handlers.logging import LogSink
from handlers.router import handle_event

NOW = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)


def make_event(
    method: str,
    path: str,
    body: object = None,
    persona: str | None = None,
    sub: str | None = None,
    email: str | None = None,
    query: dict | None = None,
) -> dict:
    event: dict = {
        "rawPath": path,
        "requestContext": {"http": {"method": method, "path": path}},
        "headers": {},
    }
    if body is not None:
        event["body"] = json.dumps(body)
    if persona is not None:
        event["headers"]["X-Demo-Persona"] = persona
    if sub is not None:
        claims = {"sub": sub, "email": email or f"{sub}@example.com"}
        event["requestContext"]["authorizer"] = {"jwt": {"claims": claims}}
    if query is not None:
        event["queryStringParameters"] = query
    return event


def call(
    fake,
    method: str,
    path: str,
    body: object = None,
    persona: str | None = None,
    sub: str | None = None,
    email: str | None = None,
    query: dict | None = None,
    now: datetime = NOW,
    log_sink: LogSink | None = None,
):
    event = make_event(method, path, body, persona, sub, email, query)
    response = handle_event(event, fake, log_fn=log_sink, now=now)
    payload = json.loads(response["body"])
    return response["statusCode"], payload, response
