"""Preloaded browser-harness helpers managed by ai-rules/install.sh.

Linked into ~/.config/browser-harness/agent-workspace/agent_helpers.py so every
browser-harness invocation has Python-side condition polling (avoiding Chrome's
background-tab setTimeout throttling), compact AX-tree search, and real
compositor pointer + keyboard input helpers for React/Ember/Vue forms.
"""
import json as _json
import time as _time
from browser_harness import helpers as _bh


def wait_until(js_predicate, timeout=5.0, poll=0.05):
    """Poll a synchronous JS expression in Python until it returns a truthy value."""
    deadline = _time.monotonic() + float(timeout)
    while True:
        val = _bh.js(js_predicate)
        if val:
            return val
        if _time.monotonic() >= deadline:
            raise TimeoutError(f"wait_until timed out after {timeout:g}s: {js_predicate}")
        _time.sleep(poll)


def ax_find(role=None, name=None, exact=False):
    """Filter Accessibility.getFullAXTree nodes in Python by role and accessible name."""
    role_q = role.lower() if isinstance(role, str) else None
    name_q = name if exact else (name.lower() if isinstance(name, str) else None)
    matches = []
    for node in _bh.cdp("Accessibility.getFullAXTree").get("nodes", []):
        if node.get("ignored"):
            continue
        node_role = str((node.get("role") or {}).get("value") or "")
        node_name = str((node.get("name") or {}).get("value") or "")
        if role_q is not None and node_role.lower() != role_q:
            continue
        if name is not None:
            if exact and node_name != name:
                continue
            if not exact and name_q not in node_name.lower():
                continue
        matches.append({
            "nodeId": node.get("nodeId"),
            "backendDOMNodeId": node.get("backendDOMNodeId"),
            "role": node_role,
            "name": node_name,
            "value": str((node.get("value") or {}).get("value") or ""),
        })
    return matches


def click_selector(selector, clicks=1, scroll=True, timeout=5.0):
    """Scroll `selector` into view, compute its viewport center, and click via CDP pointer events."""
    sel_json = _json.dumps(selector)
    scroll_stmt = "e.scrollIntoView({block:'center',inline:'center'});" if scroll else ""
    box = wait_until(
        f"(()=>{{const e=document.querySelector({sel_json});if(!e)return null;{scroll_stmt}"
        f"const r=e.getBoundingClientRect();return (r.width||r.height)?{{x:r.left+r.width/2,y:r.top+r.height/2,w:r.width,h:r.height}}:null}})()",
        timeout=timeout,
    )
    _bh.click_at_xy(box["x"], box["y"], clicks=clicks)
    return {"x": box["x"], "y": box["y"]}


def replace_input_text(selector, text, submit_key=None, timeout=5.0):
    """Click an input via CDP pointer events, clear it with select + SelectAll + Backspace, type `text`, and emit input/change."""
    click_selector(selector, scroll=True, timeout=timeout)
    sel_json = _json.dumps(selector)
    _bh.js(f"(()=>{{const e=document.querySelector({sel_json});if(e&&typeof e.select==='function')e.select()}})()")
    mods = _bh._select_all_modifier()
    select_all = {
        "key": "a",
        "code": "KeyA",
        "modifiers": mods,
        "windowsVirtualKeyCode": 65,
        "nativeVirtualKeyCode": 65,
        "commands": ["SelectAll"],
    }
    _bh.cdp("Input.dispatchKeyEvent", type="rawKeyDown", **select_all)
    _bh.cdp("Input.dispatchKeyEvent", type="keyUp", **{k: v for k, v in select_all.items() if k != "commands"})
    _bh.press_key("Backspace")
    for ch in str(text):
        _bh.press_key(ch)
    value = _bh.js(
        f"(()=>{{const e=document.querySelector({sel_json});if(!e)return null;"
        f"e.dispatchEvent(new Event('input',{{bubbles:true}}));"
        f"e.dispatchEvent(new Event('change',{{bubbles:true}}));return e.value}})()"
    )
    if submit_key:
        _bh.press_key(submit_key)
    return value
