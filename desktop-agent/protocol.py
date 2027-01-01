"""Shared authenticated protocol for the Hands-Free Alexa desktop agents."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from typing import Any

PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 64 * 1024
CLOCK_SKEW_SECONDS = 60


def canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def make_nonce() -> str:
    return secrets.token_urlsafe(24)


def sign_message(payload: dict[str, Any], token: str) -> str:
    return hmac.new(token.encode("utf-8"), canonical_json(payload), hashlib.sha256).hexdigest()


def verify_message(payload: dict[str, Any], signature: str, token: str) -> bool:
    return hmac.compare_digest(sign_message(payload, token), signature)


def make_request(command: str, args: dict[str, Any], token: str) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise TypeError("args must be a dict")
    payload = {
        "v": PROTOCOL_VERSION,
        "type": "request",
        "id": secrets.token_hex(12),
        "ts": int(time.time()),
        "nonce": make_nonce(),
        "command": command,
        "args": args,
    }
    return {"payload": payload, "sig": sign_message(payload, token)}


def validate_envelope(envelope: dict[str, Any], token: str) -> dict[str, Any]:
    if not isinstance(envelope, dict):
        raise TypeError("invalid envelope")
    payload = envelope.get("payload")
    signature = envelope.get("sig")
    if not isinstance(payload, dict) or not isinstance(signature, str):
        raise TypeError("invalid envelope fields")
    version = payload.get("v")
    if isinstance(version, bool) or version != PROTOCOL_VERSION or payload.get("type") != "request":
        raise ValueError("unsupported protocol")
    request_id = payload.get("id")
    if not isinstance(request_id, str) or not request_id:
        raise ValueError("invalid request id")
    nonce = payload.get("nonce")
    if not isinstance(nonce, str) or not nonce:
        raise ValueError("invalid nonce")
    command = payload.get("command")
    if not isinstance(command, str) or not command:
        raise ValueError("invalid command")
    args = payload.get("args")
    if args is not None and not isinstance(args, dict):
        raise ValueError("invalid args")
    timestamp = payload.get("ts")
    if isinstance(timestamp, bool) or not isinstance(timestamp, int) or abs(int(time.time()) - timestamp) > CLOCK_SKEW_SECONDS:
        raise ValueError("stale request")
    if not verify_message(payload, signature, token):
        raise ValueError("authentication failed")
    return payload


def make_response(request_id: str, ok: bool, result: Any = None, error: str | None = None) -> dict[str, Any]:
    return {
        "v": PROTOCOL_VERSION,
        "type": "response",
        "id": request_id,
        "ok": ok,
        "result": result,
        "error": error,
    }
