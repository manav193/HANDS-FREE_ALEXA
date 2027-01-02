"""Manual LAN smoke-test client.

Usage:
    python test_client.py --host 192.168.1.20 --token YOUR_TOKEN ping
    python test_client.py --host 192.168.1.20 --token YOUR_TOKEN open_app --name chrome

This is intentionally separate from the Android app. It lets us validate the
agent/protocol while the tablet integration is still being developed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os

import websockets
from protocol import make_request


def _format_ws_uri(host: str, port: int) -> str:
    formatted_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
    return f"ws://{formatted_host}:{port}"


async def send(host: str, port: int, token: str, command: str, args: dict) -> dict:
    uri = _format_ws_uri(host, port)
    async with websockets.connect(uri, max_size=64 * 1024, open_timeout=5, close_timeout=5) as ws:
        await ws.send(json.dumps(make_request(command, args, token), ensure_ascii=False, separators=(",", ":")))
        response = json.loads(await ws.recv())
        print(json.dumps(response, indent=2, ensure_ascii=False))
        return response


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default=os.environ.get("HANDSFREE_AGENT_TOKEN"), help="shared secret (or set HANDSFREE_AGENT_TOKEN)")
    parser.add_argument("command", choices=["ping", "status", "open_app", "open_url", "type_text", "key", "hotkey", "media", "move_mouse", "click"])
    parser.add_argument("--name")
    parser.add_argument("--url")
    parser.add_argument("--text")
    parser.add_argument("--key")
    parser.add_argument("--keys", nargs="+")
    parser.add_argument("--action")
    parser.add_argument("--x", type=int)
    parser.add_argument("--y", type=int)
    parser.add_argument("--button")
    args = parser.parse_args()

    if not args.token:
        raise SystemExit("Provide --token or set HANDSFREE_AGENT_TOKEN")

    raw_args = {
        "name": args.name,
        "url": args.url,
        "text": args.text,
        "key": args.key,
        "keys": args.keys,
        "action": args.action,
        "x": args.x,
        "y": args.y,
        "button": args.button if args.button is not None else ("left" if args.command == "click" else None),
    }
    payload = {k: v for k, v in raw_args.items() if v is not None}
    response = asyncio.run(send(args.host, args.port, args.token, args.command, payload))
    if not response.get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
