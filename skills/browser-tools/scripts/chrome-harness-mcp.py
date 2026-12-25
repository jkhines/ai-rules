#!/usr/bin/env python3
"""Stdio Model Context Protocol (MCP) server for persistent Google Chrome browser-harness execution.

Uses only the Python 3 standard library. Runs outside the agent's terminal sandbox so multi-step
browser-harness Python scripts execute directly against the persistent BU_NAME=google-chrome daemon
without sandbox filesystem failures, 10-second background-task promotions, or repeated Chrome
remote-debugging approval prompts.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import sys
from pathlib import Path

_CORE_PATH = Path(__file__).resolve().parent / "chrome-harness"
_LOADER = importlib.machinery.SourceFileLoader("chrome_harness_core", str(_CORE_PATH))
_SPEC = importlib.util.spec_from_loader("chrome_harness_core", _LOADER)
assert _SPEC is not None and _SPEC.loader is not None
_CORE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_CORE)

SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")

INSTRUCTIONS = (
    "Persistent signed-in Google Chrome automation via browser-harness (daemon BU_NAME=google-chrome).\n"
    "1. Tool selection order: use built-in search/fetch for public pages, service MCP servers or API env vars "
    "(external-services skill) for authenticated services, and chrome-devtools MCP (headless) for unauthenticated "
    "web dev/QA. Use chrome-harness ONLY when a task requires the user's signed-in Google Chrome session or custom "
    "Python/CDP batching. Read browser-tools/SKILL.md and browser-harness/SKILL.md for complex workflows.\n"
    "2. Session persistence & isolation: ALWAYS pass `owner` set to your current conversation or session ID. "
    "The single `google-chrome` daemon and your conversation's tabs stay open across turns so Chrome asks for "
    "'Allow remote debugging?' at most once per Chrome browser launch. NEVER run `browser-harness --reload`, and "
    "do NOT call `chrome_release` at the end of a turn (call `chrome_release` only when the user explicitly asks to "
    "close automation tabs).\n"
    "3. Performance & reliability: batch multi-step interactions in one `chrome_exec` call. For bulk reads in a "
    "signed-in SPA, export JSON/in-memory state once to session scratch and analyze locally in Python. Focus "
    "emulation is enabled automatically on background tabs. Never use `setTimeout` promises inside `js(...)` or "
    "fixed multi-second sleeps; use `wait_until(js_predicate)`, `click_selector(sel)`, `replace_input_text(sel, text)`, "
    "and `ax_find(role, name)`. Verify data mutations via reloaded DOM/model state rather than background screenshots.\n"
    "4. Diagnostics: call `chrome_status` ONLY on IPC, socket, or CDP transport errors, never on JS exceptions or "
    "missing UI selectors (print structured `{ok, error}` with exit 0 for UI checks)."
)

TOOLS = [
    {
        "name": "chrome_exec",
        "description": (
            "Execute batched browser-harness Python code against the persistent signed-in Google Chrome daemon "
            "(BU_NAME=google-chrome). Pre-imports all browser-harness helpers (new_tab, goto_url, page_info, js, cdp, "
            "click_at_xy, fill_input, press_key, list_tabs, switch_tab, wait_for_load, wait_for_element) plus "
            "agent_helpers (wait_until, ax_find, click_selector, replace_input_text). Always pass `owner` set to your "
            "conversation or session ID to isolate and reuse tabs across turns without closing the Chrome session."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Python code to execute in browser-harness. Print output to stdout.",
                },
                "owner": {
                    "type": "string",
                    "description": "Conversation or session identifier for BH_OWNER tab isolation.",
                },
                "timeout_s": {
                    "type": "number",
                    "description": "Execution timeout in seconds (default 45, max 180).",
                },
            },
            "required": ["code"],
        },
    },
    {
        "name": "chrome_status",
        "description": (
            "Non-networked JSON health check for the persistent Google Chrome browser-harness daemon and "
            "DevToolsActivePort socket ownership. Call ONLY after an IPC, socket, or CDP transport failure."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {
                    "type": "string",
                    "description": "Optional conversation or session identifier.",
                }
            },
        },
    },
    {
        "name": "chrome_release",
        "description": (
            "Release this owner's unmarked tabs on the persistent Google Chrome daemon while keeping the Chrome "
            "CDP connection alive. Do NOT call at the end of normal turns; call only when the user asks to close "
            "automation tabs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {
                    "type": "string",
                    "description": "Conversation or session identifier whose unmarked tabs should be released.",
                }
            },
        },
    },
]


def _reply(req_id, result=None, error=None) -> None:
    msg = {"jsonrpc": "2.0", "id": req_id}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    sys.stdout.write(json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _tool_result(text: str, is_error: bool = False) -> dict:
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def _handle_call(params: dict) -> tuple[dict | None, dict | None]:
    name = params.get("name")
    args = params.get("arguments") or {}
    if not isinstance(args, dict):
        return None, {"code": -32602, "message": "Invalid arguments: expected object"}

    owner = args.get("owner")
    if name == "chrome_exec":
        code = args.get("code")
        if not isinstance(code, str) or not code.strip():
            return _tool_result("Missing required non-empty `code` string.", is_error=True), None
        timeout_s = args.get("timeout_s", 45.0)
        try:
            timeout_val = float(timeout_s) if timeout_s is not None else 45.0
        except (TypeError, ValueError):
            return _tool_result(f"Invalid timeout_s: {timeout_s!r}", is_error=True), None
        rc, out, err = _CORE.exec_code(code, owner=owner, timeout_s=timeout_val)
        combined = out
        if err:
            combined = f"{out}\n[stderr]\n{err}".strip() if out else err.strip()
        if rc != 0:
            return _tool_result(combined or f"chrome_exec exited with status {rc}", is_error=True), None
        return _tool_result(combined if combined else "(ok)"), None

    if name == "chrome_status":
        _healthy, report = _CORE.check_status(owner=owner)
        return _tool_result(json.dumps(report, sort_keys=True)), None

    if name == "chrome_release":
        rc, report = _CORE.release_owner(owner=owner)
        return _tool_result(json.dumps(report, sort_keys=True), is_error=(rc != 0)), None

    return None, {"code": -32602, "message": f"Unknown tool: {name}"}


def _handle_message(msg: dict) -> None:
    method = msg.get("method")
    has_id = "id" in msg
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if not has_id:
        return

    if method == "initialize":
        requested = str(params.get("protocolVersion") or "")
        version = requested if requested in SUPPORTED_PROTOCOLS else "2025-06-18"
        _reply(
            req_id,
            result={
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "chrome-harness", "version": "1.0.0"},
                "instructions": INSTRUCTIONS,
            },
        )
        return

    if method == "ping":
        _reply(req_id, result={})
        return

    if method == "tools/list":
        _reply(req_id, result={"tools": TOOLS})
        return

    if method == "tools/call":
        if not isinstance(params, dict):
            _reply(req_id, error={"code": -32602, "message": "Invalid params"})
            return
        result, err = _handle_call(params)
        if err is not None:
            _reply(req_id, error=err)
        else:
            _reply(req_id, result=result)
        return

    if method == "resources/list":
        _reply(req_id, result={"resources": []})
        return

    if method == "prompts/list":
        _reply(req_id, result={"prompts": []})
        return

    _reply(req_id, error={"code": -32601, "message": f"Method not found: {method}"})


def serve_stdio() -> int:
    stream = sys.stdin.buffer
    while True:
        line = stream.readline()
        if not line:
            return 0
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stream.readline()
                if not hdr or not hdr.strip():
                    break
            body = stream.read(length)
            raw_text = body.decode("utf-8", errors="replace")
        else:
            raw_text = stripped.decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw_text)
        except ValueError as exc:
            _reply(None, error={"code": -32700, "message": f"Parse error: {exc}"})
            continue
        if isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    _handle_message(item)
        elif isinstance(payload, dict):
            _handle_message(payload)


if __name__ == "__main__":
    sys.exit(serve_stdio())
