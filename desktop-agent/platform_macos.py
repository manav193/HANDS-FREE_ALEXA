"""macOS Catalina-compatible implementation for the Hands-Free Alexa agent."""

from __future__ import annotations

import os
import subprocess
import webbrowser
from typing import Any
from urllib.parse import urlparse

import pyautogui

APP_ALIASES = {
    "safari": "Safari",
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "finder": "Finder",
    "terminal": "Terminal",
    "notes": "Notes",
    "calculator": "Calculator",
    "music": "Music",
}

MEDIA_KEYS = {
    "play_pause": "playpause",
    "next": "nexttrack",
    "previous": "prevtrack",
    "volume_up": "volumeup",
    "volume_down": "volumedown",
    "mute": "volumemute",
}


class MacController:
    def ping(self, args: dict[str, Any]) -> dict[str, str]:
        return {"pong": "macos"}

    def status(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"platform": "macos", "ready": True, "pid": os.getpid()}

    def open_app(self, args: dict[str, Any]) -> dict[str, str]:
        name = str(args.get("name", "")).strip().lower()
        app = APP_ALIASES.get(name)
        if app is None:
            raise ValueError("app is not allow-listed")
        subprocess.run(["open", "-a", app], check=True)
        return {"opened": app}

    def open_url(self, args: dict[str, Any]) -> dict[str, str]:
        raw_url = args.get("url")
        url = raw_url.strip() if isinstance(raw_url, str) else ""
        parsed = urlparse(url)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            raise ValueError("only http(s) URLs are allowed")
        webbrowser.open(url, new=2)
        return {"opened": url}

    def type_text(self, args: dict[str, Any]) -> dict[str, int]:
        text = args.get("text")
        if not isinstance(text, str):
            raise ValueError("text must be a string")
        if len(text) > 2000:
            raise ValueError("text too long")
        # pyautogui.write is intentionally used only for basic ASCII typing.
        # Unicode input can be added later with the macOS clipboard bridge.
        pyautogui.write(text, interval=0.005)
        return {"characters": len(text)}

    def key(self, args: dict[str, Any]) -> dict[str, str]:
        key = str(args.get("key", "")).strip().lower()
        allowed = {"enter", "esc", "escape", "tab", "space", "backspace", "delete", "up", "down", "left", "right", "home", "end", "pageup", "pagedown"}
        allowed.update({f"f{i}" for i in range(1, 13)})
        if key not in allowed:
            raise ValueError("key is not allow-listed")
        pyautogui.press("esc" if key == "escape" else key)
        return {"key": key}

    def hotkey(self, args: dict[str, Any]) -> dict[str, Any]:
        keys = args.get("keys")
        if not isinstance(keys, list) or not 2 <= len(keys) <= 4:
            raise ValueError("hotkey requires 2-4 keys")
        keys = [str(k).lower() for k in keys]
        allowed = {"ctrl", "shift", "alt", "command", "cmd", "enter", "esc", "tab", "space", "c", "v", "x", "a", "z", "s", "f"}
        if any(k not in allowed for k in keys):
            raise ValueError("hotkey contains a non-allow-listed key")
        normalized = ["command" if k == "cmd" else k for k in keys]
        pyautogui.hotkey(*normalized)
        return {"keys": normalized}

    def media(self, args: dict[str, Any]) -> dict[str, str]:
        action = str(args.get("action", "")).strip().lower()
        key = MEDIA_KEYS.get(action)
        if key is None:
            raise ValueError("media action is not allow-listed")
        pyautogui.press(key)
        return {"action": action}

    def move_mouse(self, args: dict[str, Any]) -> dict[str, int]:
        raw_x, raw_y = args.get("x"), args.get("y")
        if isinstance(raw_x, bool) or isinstance(raw_y, bool) or not isinstance(raw_x, int) or not isinstance(raw_y, int):
            raise ValueError("x and y must be integers")
        pyautogui.moveTo(raw_x, raw_y, duration=0.1)
        return {"x": raw_x, "y": raw_y}

    def click(self, args: dict[str, Any]) -> dict[str, str]:
        button = str(args.get("button", "left")).lower()
        if button not in {"left", "right", "middle"}:
            raise ValueError("invalid mouse button")
        pyautogui.click(button=button)
        return {"button": button}
