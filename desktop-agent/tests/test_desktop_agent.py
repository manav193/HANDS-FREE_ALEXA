"""Unit tests for the Hands-Free Alexa desktop agent."""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
import time
import types
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

import protocol

TOKEN = "a" * 32


class FakeWebSocket:
    def __init__(self, incoming: list[str | bytes]):
        self.remote_address = ("127.0.0.1", 54321)
        self._incoming = list(incoming)
        self.sent: list[str] = []
        self.closed: tuple[int, str] | None = None

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._incoming:
            raise StopAsyncIteration
        return self._incoming.pop(0)

    async def send(self, data: str) -> None:
        self.sent.append(data)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = (code, reason)


class FakeController:
    def ping(self, args: dict[str, Any]) -> dict[str, str]:
        return {"pong": "test"}

    def status(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"platform": "test", "ready": True}

    def open_app(self, args: dict[str, Any]) -> dict[str, str]:
        return {"opened": str(args.get("name", ""))}

    def open_url(self, args: dict[str, Any]) -> dict[str, str]:
        return {"opened": str(args.get("url", ""))}

    def type_text(self, args: dict[str, Any]) -> dict[str, int]:
        return {"characters": len(str(args.get("text", "")))}

    def key(self, args: dict[str, Any]) -> dict[str, str]:
        return {"key": str(args.get("key", ""))}

    def hotkey(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"keys": args.get("keys", [])}

    def media(self, args: dict[str, Any]) -> dict[str, str]:
        return {"action": str(args.get("action", ""))}

    def move_mouse(self, args: dict[str, Any]) -> dict[str, int]:
        return {"x": int(args["x"]), "y": int(args["y"])}

    def click(self, args: dict[str, Any]) -> dict[str, str]:
        return {"button": str(args.get("button", "left"))}


def _import_with_stubs(module_name: str, stubs: dict[str, Any]):
    saved = {name: sys.modules.get(name) for name in stubs}
    try:
        sys.modules.update(stubs)
        if module_name in sys.modules:
            del sys.modules[module_name]
        return importlib.import_module(module_name)
    finally:
        for name, prev in saved.items():
            if prev is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prev


def test_protocol_roundtrip():
    envelope = protocol.make_request("ping", {}, TOKEN)
    payload = protocol.validate_envelope(envelope, TOKEN)
    assert payload["command"] == "ping"
    assert payload["args"] == {}
    assert payload["v"] == protocol.PROTOCOL_VERSION


def test_protocol_rejects_bad_signature():
    envelope = protocol.make_request("ping", {}, TOKEN)
    with pytest.raises(ValueError, match="authentication failed"):
        protocol.validate_envelope(envelope, "b" * 32)


def test_protocol_rejects_stale_and_bool_fields():
    envelope = protocol.make_request("ping", {}, TOKEN)
    envelope["payload"]["ts"] = int(time.time()) - protocol.CLOCK_SKEW_SECONDS - 10
    envelope["sig"] = protocol.sign_message(envelope["payload"], TOKEN)
    with pytest.raises(ValueError, match="stale request"):
        protocol.validate_envelope(envelope, TOKEN)

    envelope = protocol.make_request("ping", {}, TOKEN)
    envelope["payload"]["v"] = True
    envelope["sig"] = protocol.sign_message(envelope["payload"], TOKEN)
    with pytest.raises(ValueError, match="unsupported protocol"):
        protocol.validate_envelope(envelope, TOKEN)

    envelope = protocol.make_request("ping", {}, TOKEN)
    envelope["payload"]["ts"] = True
    envelope["sig"] = protocol.sign_message(envelope["payload"], TOKEN)
    with pytest.raises(ValueError, match="stale request"):
        protocol.validate_envelope(envelope, TOKEN)


def test_protocol_rejects_missing_or_invalid_fields():
    with pytest.raises(TypeError):
        protocol.validate_envelope("not-a-dict", TOKEN)  # type: ignore[arg-type]

    envelope = protocol.make_request("ping", {}, TOKEN)
    envelope["payload"]["args"] = ["not-a-dict"]
    envelope["sig"] = protocol.sign_message(envelope["payload"], TOKEN)
    with pytest.raises(ValueError, match="invalid args"):
        protocol.validate_envelope(envelope, TOKEN)

    envelope = protocol.make_request("ping", {}, TOKEN)
    envelope["payload"]["nonce"] = ""
    envelope["sig"] = protocol.sign_message(envelope["payload"], TOKEN)
    with pytest.raises(ValueError, match="invalid nonce"):
        protocol.validate_envelope(envelope, TOKEN)


def test_agent_handle_success_replay_and_stale_id_reset():
    fake_ws_mod = types.ModuleType("websockets")
    agent_mod = _import_with_stubs("agent", {"websockets": fake_ws_mod})
    agent = agent_mod.DesktopAgent(TOKEN, platform_controller=FakeController())

    req1 = protocol.make_request("ping", {}, TOKEN)
    raw1 = json.dumps(req1)
    # 1) valid request, 2) replay of req1, 3) invalid JSON (must NOT reuse req1's id), 4) binary frame
    ws = FakeWebSocket([raw1, raw1, "{bad-json", b"\x00\x01"])
    asyncio.run(agent.handle(ws))

    responses = [json.loads(m) for m in ws.sent]
    assert len(responses) == 4
    assert responses[0]["ok"] is True
    assert responses[0]["id"] == req1["payload"]["id"]
    assert responses[0]["result"] == {"pong": "test"}

    assert responses[1]["ok"] is False
    assert "replayed" in responses[1]["error"]

    assert responses[2]["ok"] is False
    assert responses[2]["id"] == "unknown"

    assert responses[3]["ok"] is False
    assert responses[3]["id"] == "unknown"
    assert "binary" in responses[3]["error"]


def test_agent_rejects_oversized_frame():
    fake_ws_mod = types.ModuleType("websockets")
    agent_mod = _import_with_stubs("agent", {"websockets": fake_ws_mod})
    agent = agent_mod.DesktopAgent(TOKEN, platform_controller=FakeController())

    ws = FakeWebSocket(["x" * (protocol.MAX_MESSAGE_BYTES + 1)])
    asyncio.run(agent.handle(ws))
    assert ws.closed == (1009, "message too large")


def test_test_client_send_passes_token():
    sent_messages: list[str] = []

    class DummyClientWS:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def send(self, data: str):
            sent_messages.append(data)

        async def recv(self) -> str:
            payload = json.loads(sent_messages[-1])["payload"]
            return json.dumps(protocol.make_response(payload["id"], True, result={"pong": "ok"}))

    fake_ws_mod = types.ModuleType("websockets")
    fake_ws_mod.connect = lambda *a, **kw: DummyClientWS()  # type: ignore[attr-defined]
    client_mod = _import_with_stubs("test_client", {"websockets": fake_ws_mod})

    resp = asyncio.run(client_mod.send("127.0.0.1", 8765, TOKEN, "ping", {}))
    assert resp["ok"] is True
    envelope = json.loads(sent_messages[0])
    validated = protocol.validate_envelope(envelope, TOKEN)
    assert validated["command"] == "ping"


def test_windows_controller_validation():
    fake_pyautogui = MagicMock()
    win_mod = _import_with_stubs("platform_windows", {"pyautogui": fake_pyautogui})
    ctrl = win_mod.WindowsController()

    assert ctrl.ping({}) == {"pong": "windows"}
    with pytest.raises(ValueError, match="allow-listed"):
        ctrl.open_app({"name": "cmd"})
    with pytest.raises(ValueError, match="http"):
        ctrl.open_url({"url": "file:///etc/passwd"})
    with pytest.raises(ValueError, match="http"):
        ctrl.open_url({"url": "https://"})
    with pytest.raises(ValueError, match="string"):
        ctrl.type_text({"text": None})
    with pytest.raises(ValueError, match="integers"):
        ctrl.move_mouse({"x": True, "y": 10})
    with pytest.raises(ValueError, match="integers"):
        ctrl.move_mouse({"x": 10})
    with pytest.raises(ValueError, match="integers"):
        ctrl.move_mouse({"x": 10.5, "y": 20})

    with patch.object(win_mod.webbrowser, "open") as mock_open:
        assert ctrl.open_url({"url": "https://example.com"}) == {"opened": "https://example.com"}
        mock_open.assert_called_once()


def test_macos_controller_validation():
    fake_pyautogui = MagicMock()
    mac_mod = _import_with_stubs("platform_macos", {"pyautogui": fake_pyautogui})
    ctrl = mac_mod.MacController()

    assert ctrl.ping({}) == {"pong": "macos"}
    assert ctrl.hotkey({"keys": ["cmd", "c"]}) == {"keys": ["command", "c"]}
    fake_pyautogui.hotkey.assert_called_once_with("command", "c")

    with pytest.raises(ValueError, match="allow-listed"):
        ctrl.open_app({"name": "bash"})
    with pytest.raises(ValueError, match="http"):
        ctrl.open_url({"url": "http://"})
    with pytest.raises(ValueError, match="string"):
        ctrl.type_text({})
    with pytest.raises(ValueError, match="integers"):
        ctrl.move_mouse({"x": None, "y": 5})
    with pytest.raises(ValueError, match="integers"):
        ctrl.move_mouse({"x": "10", "y": 5})


def test_agent_retains_nonce_across_full_skew_window():
    fake_ws_mod = types.ModuleType("websockets")
    agent_mod = _import_with_stubs("agent", {"websockets": fake_ws_mod})
    agent = agent_mod.DesktopAgent(TOKEN, platform_controller=FakeController())

    base_time = 1_700_000_000.0
    with patch.object(agent_mod.time, "time", return_value=base_time):
        agent._record_nonce("nonce-1")

    # Still within 2 * CLOCK_SKEW_SECONDS, so replay must still be rejected.
    with patch.object(agent_mod.time, "time", return_value=base_time + protocol.CLOCK_SKEW_SECONDS + 30):
        with pytest.raises(ValueError, match="replayed"):
            agent._record_nonce("nonce-1")


def test_test_client_formats_ipv6_uri():
    fake_ws_mod = types.ModuleType("websockets")
    client_mod = _import_with_stubs("test_client", {"websockets": fake_ws_mod})
    assert client_mod._format_ws_uri("127.0.0.1", 8765) == "ws://127.0.0.1:8765"
    assert client_mod._format_ws_uri("::1", 8765) == "ws://[::1]:8765"
    assert client_mod._format_ws_uri("[::1]", 8765) == "ws://[::1]:8765"
