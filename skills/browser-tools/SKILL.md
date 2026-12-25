---
name: browser-tools
description: >-
  Choose search/fetch, API/MCP, Chrome DevTools MCP, or chrome-harness for web QA and signed-in Chrome.
---
# Browser tools

## Tool selection

Use a browser only to observe a rendered page or a live runtime that no tool, MCP server, or API call exposes. Resolve web tasks in this order.

1. For public pages, documentation, research, and web search, use the built-in search and fetch tools.
2. For content behind a login, use that service's MCP server, or its API with the credentials already in the environment. Follow the `external-services` skill. Never open a browser to sign in to a service whose token or key is already set.
3. Before launching a browser, name the observation that only the rendered page or the live runtime supplies: client-side rendering, layout, interaction, console output, network traffic, or a performance measurement. Search the available tools for a match first, including deferred tools reachable through `ToolSearch`. A browser that duplicates an existing tool or API is wasted work and added risk.
4. When a page needs the user's signed-in session and no MCP server or API credential covers the task, use `chrome-harness` (`browser-harness` attached to the user's normal Google Chrome), as the "browser-harness execution" section describes. Never drive a sign-in screen or type a credential.
5. For web development, debugging, performance work, accessibility inspection, repeatable QA, DOM inspection, console and network analysis, Lighthouse, memory analysis, and browser emulation on pages that need no sign-in, use Chrome DevTools MCP. It manages its own Chrome instance. Run it headless unless a human must watch.
6. Use `chrome-harness` for every task that needs the user's signed-in session, and for any task that needs a capability Chrome DevTools MCP does not provide or cannot complete: open-ended web operations requiring custom recovery, arbitrary Python or direct raw CDP, or custom or persistent site helpers.
7. State why before switching tools. Do not use fallback tooling to bypass authentication, authorization, or consent.
8. Validate browser work from rendered or runtime state. For data edits in background tabs, reload the page and verify from DOM, accessibility-tree, or in-memory application state rather than calling `capture_screenshot` (overriding `browser-harness`'s default screenshot rule, because occluded background tabs can stall compositor frame capture). Reserve `capture_screenshot` for visual or layout checks or explicit user requests, and never retry a background screenshot that times out.
9. When Chrome DevTools MCP `take_screenshot` times out, capture with the command line instead: `google-chrome --headless=new --disable-gpu --force-color-profile=srgb --window-size=WxH --screenshot=out.png <url>`. Headless Chrome inherits the operating system's dark color scheme, so force the light theme in the page when a light capture is needed.

## Chrome requirement

Browser automation must use Google Chrome explicitly. Do not use Vivaldi, Firefox, Chromium, or another browser unless the user explicitly overrides this requirement for a named task.

## browser-harness execution

Every `browser-harness` task attaches to the user's normal Google Chrome profile (`~/.config/google-chrome`), which has remote debugging turned on at `chrome://inspect/#remote-debugging`. That profile holds the signed-in sessions and the password manager. Google refuses sign-in in a separate automated profile, so never launch Chrome with `--user-data-dir` or `--remote-debugging-port`.

`install.sh` installs three entrypoints from `scripts/` into `~/.local/bin/` and links `scripts/agent_helpers.py` into `~/.config/browser-harness/agent-workspace/agent_helpers.py`:
- `chrome-harness-mcp` (`chrome-harness` stdio MCP server in `mcp.json`): exposes `chrome_exec(code, owner, timeout_s)`, `chrome_status(owner)`, and `chrome_release(owner)` outside the terminal sandbox.
- `chrome-harness` (`chrome-harness exec <script.py>`, `chrome-harness status`, `chrome-harness release`): prefix-matchable command-line runner when MCP tools are unavailable.
- `attach-chrome.sh`: ensures Google Chrome is running, disables `browser-harness` telemetry, and verifies via socket ownership that the single persistent daemon `BU_NAME=google-chrome` is connected exclusively to the port in `~/.config/google-chrome/DevToolsActivePort`.

All conversations and concurrent tasks share that one persistent `BU_NAME=google-chrome` daemon without an idle-exit timeout, isolating their tabs with `BH_OWNER` so Chrome asks `"Allow remote debugging?"` at most once per Chrome browser launch.

Follow this order.

1. Read the `browser-harness` skill.
2. Prefer the `chrome-harness` MCP tool `chrome_exec(code=..., owner=..., timeout_s=45)` whenever `chrome-harness` is registered in the harness's MCP servers. Always pass `owner` set to the current conversation or session ID so concurrent sessions isolate their tabs and follow-up turns reuse your session's tabs.
3. When MCP tools are unavailable, write multi-step Python scripts to a file in the session scratch directory and run `chrome-harness exec /path/to/script.py` (outside the terminal sandbox if the harness sandboxes shell commands). Avoid leading `VAR=val` assignments, `env` wrappers, command substitutions, and multi-line heredocs so binary-prefix command approvals remain stable. Never run bare `browser-harness` without `chrome-harness` or the `attach-chrome.sh` environment, because default discovery falls back to port 9222 where another browser can listen.
4. If Chrome shows a remote-debugging approval dialog on the first connection after Chrome launches, ask the user to click Allow, then retry the same `chrome_exec` or `chrome-harness exec` call. If connection fails for any other reason, stop and report its message.
5. For multi-record reads, audits, or searches in a signed-in single-page application, first check for same-origin JSON endpoints or in-memory client state (for example Redux, Pinia, Apollo, or Ember `entityManager`), export once to the session scratch directory, and analyze locally in sandboxed Python. Use live UI interaction strictly for mutations so application validation and sync persistence run normally.
6. Check `list_tabs()` first and reuse your owner's existing tab for a site across follow-up turns, calling `new_tab(url)` only when your owner does not yet hold a tab for that site.
7. Focus emulation (`Emulation.setFocusEmulationEnabled`) is enabled automatically on attached background tabs, and `agent_helpers.py` preloads `wait_until(js_predicate, timeout=5.0, poll=0.05)`, `ax_find(role=None, name=None, exact=False)`, `click_selector(selector, clicks=1, scroll=True, timeout=5.0)`, and `replace_input_text(selector, text, submit_key=None, timeout=5.0)`. Batch multi-step interactions into one `chrome_exec` call. Never use `setTimeout` promises inside `js(...)` (which Chromium throttles in background tabs until `Runtime.evaluate` times out at 30 seconds), and avoid fixed multi-second `time.sleep` waits after page load. Poll DOM readiness in Python with `wait_until` instead.
8. If a page shows a sign-in, passkey, MFA, or consent screen, stop and ask the user to complete it in Chrome.
9. Run `chrome_status` (or `chrome-harness status`) ONLY on IPC, socket, or CDP transport errors (`ConnectionRefusedError`, missing `.sock`, `cdp-mismatch`, `tab-crashed`, or `_IPCResponseTimeout`), and re-attach only when `healthy` is `false`. Never run `doctor` or `attach-chrome.sh` after a JavaScript evaluation exception or a missing UI selector. Catch uncertain DOM checks inside the script and print structured `{ok, error}` JSON with exit code 0.
10. Keep the `BU_NAME=google-chrome` daemon and your conversation's tabs open across turns and after replies. Never run `browser-harness --reload` at the end of a turn or task, and call `chrome_release` (or `chrome-harness release`) only when the user explicitly asks to close automation tabs.
