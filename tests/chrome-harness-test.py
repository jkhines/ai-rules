#!/usr/bin/env python3
"""Behavior tests for browser-tools automation: attach-chrome.sh, chrome-harness, chrome-harness-mcp.py, and agent_helpers.py."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_DIR / "skills" / "browser-tools" / "scripts"
ATTACH_SCRIPT = SCRIPTS_DIR / "attach-chrome.sh"
CLI_SCRIPT = SCRIPTS_DIR / "chrome-harness"
MCP_SCRIPT = SCRIPTS_DIR / "chrome-harness-mcp.py"
AGENT_HELPERS = SCRIPTS_DIR / "agent_helpers.py"


def _write_exe(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


class HarnessFixture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.home = self.root / "home"
        self.bin_dir = self.root / "bin"
        self.log_file = self.root / "calls.jsonl"
        self.home.mkdir(parents=True)
        self.bin_dir.mkdir(parents=True)

        chrome_cfg = self.home / ".config" / "google-chrome"
        chrome_cfg.mkdir(parents=True)
        (chrome_cfg / "DevToolsActivePort").write_text("39141\n/devtools/browser/test-guid\n", encoding="utf-8")

        bh_cfg = self.home / ".config" / "browser-harness"
        (bh_cfg / "runtime").mkdir(parents=True)
        (bh_cfg / "tmp").mkdir(parents=True)
        (bh_cfg / "telemetry.json").write_text('{"enabled": false}\n', encoding="utf-8")

        _write_exe(
            self.bin_dir / "google-chrome",
            f"#!/usr/bin/env python3\nimport json\nopen({str(self.log_file)!r}, 'a').write(json.dumps({{'cmd': 'google-chrome'}}) + '\\n')\n",
        )
        _write_exe(
            self.bin_dir / "ss",
            """#!/usr/bin/env python3
import os, sys
args = " ".join(sys.argv[1:])
port = os.environ.get("FAKE_CHROME_PORT", "39141")
peers = os.environ.get("FAKE_DAEMON_PEERS", "39141").split(",")
pid = os.environ.get("FAKE_DAEMON_PID", "4242")
if "-tlnpH" in args:
    if f":{port}" in args and os.environ.get("FAKE_CHROME_DOWN") != "1":
        print(f'0 128 127.0.0.1:{port} 0.0.0.0:* users:(("chrome",pid=1111,fd=9))')
elif "-tnpH" in args:
    for p in peers:
        p = p.strip()
        if p:
            print(f'0 0 127.0.0.1:55000 127.0.0.1:{p} users:(("python3",pid={pid},fd=7))')
""",
        )
        _write_exe(
            self.bin_dir / "browser-harness",
            f"""#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
stdin = "" if sys.stdin.isatty() else sys.stdin.read()
rec = {{
    "cmd": "browser-harness",
    "args": args,
    "stdin": stdin.strip(),
    "BU_NAME": os.environ.get("BU_NAME"),
    "BU_CDP_WS": os.environ.get("BU_CDP_WS"),
    "BH_OWNER": os.environ.get("BH_OWNER"),
    "BH_IDLE_EXIT": os.environ.get("BH_IDLE_EXIT"),
    "BH_IDLE_TIMEOUT": os.environ.get("BH_IDLE_TIMEOUT"),
    "BH_OWNS_BROWSER": os.environ.get("BH_OWNS_BROWSER"),
    "BH_CLOSE_IDLE_TABS": os.environ.get("BH_CLOSE_IDLE_TABS"),
}}
open({str(self.log_file)!r}, "a").write(json.dumps(rec) + "\\n")
name = os.environ.get("BU_NAME") or "default"
rt = pathlib.Path(os.environ["HOME"]) / ".config" / "browser-harness" / "runtime"
rt.mkdir(parents=True, exist_ok=True)
if "--reload" in args:
    (rt / f"bu-{{name}}.pid").unlink(missing_ok=True)
    (rt / f"bu-{{name}}.sock").unlink(missing_ok=True)
    sys.exit(0)
if args[:2] == ["doctor", "--json"]:
    healthy = os.environ.get("FAKE_DOCTOR_UNHEALTHY") != "1" and (rt / f"bu-{{name}}.pid").exists()
    print(json.dumps({{"healthy": healthy, "daemon": {{"name": name, "alive": healthy, "browser_ready": healthy}}}}))
    sys.exit(0 if healthy else 1)
pid = os.environ.get("FAKE_DAEMON_PID", "4242")
(rt / f"bu-{{name}}.pid").write_text(json.dumps({{"pid": int(pid)}}))
(rt / f"bu-{{name}}.sock").write_text("")
if os.environ.get("FAKE_ATTACH_ESTABLISH", "1") == "1":
    pass
if stdin:
    if "FAKE_FAIL_EXEC" in stdin:
        print("simulated error", file=sys.stderr)
        sys.exit(1)
    if "PRINT_ENV" in stdin:
        print(json.dumps({{"BU_NAME": name, "BH_OWNER": os.environ.get("BH_OWNER"), "BU_CDP_WS": os.environ.get("BU_CDP_WS")}}))
""",
        )

    def tearDown(self):
        bh_rt = self.home / ".config" / "browser-harness" / "runtime"
        if bh_rt.exists():
            bh_rt.chmod(0o700)
        bh_dir = self.home / ".config" / "browser-harness"
        if bh_dir.exists():
            bh_dir.chmod(0o700)
        self._tmp.cleanup()

    def _calls(self):
        if not self.log_file.exists():
            return []
        return [json.loads(line) for line in self.log_file.read_text(encoding="utf-8").splitlines() if line.strip()]

    def _env(self, **extra):
        env = {
            **os.environ,
            "HOME": str(self.home),
            "PATH": f"{self.bin_dir}:{os.environ['PATH']}",
        }
        for k in ("BH_RUNTIME_DIR", "BH_HOME", "BROWSER_HARNESS_HOME", "XDG_CONFIG_HOME"):
            env.pop(k, None)
        env.update(extra)
        return env


class AttachChromeTests(HarnessFixture):
    def test_fails_fast_when_runtime_dir_is_read_only_without_launching_chrome(self):
        rt = self.home / ".config" / "browser-harness" / "runtime"
        rt.chmod(0o500)
        t0 = time.monotonic()
        res = subprocess.run(
            [str(ATTACH_SCRIPT)],
            env=self._env(FAKE_CHROME_DOWN="1"),
            capture_output=True,
            text=True,
        )
        elapsed = time.monotonic() - t0
        self.assertNotEqual(res.returncode, 0)
        self.assertLess(elapsed, 0.5)
        self.assertIn("chrome-harness", res.stderr)
        self.assertEqual([c for c in self._calls() if c["cmd"] == "google-chrome"], [])

    def test_uses_persistent_google_chrome_daemon_and_clears_idle_exit_vars(self):
        res = subprocess.run(
            [str(ATTACH_SCRIPT)],
            env=self._env(
                FAKE_DAEMON_PEERS="39141",
                BH_IDLE_EXIT="10",
                BH_IDLE_TIMEOUT="10",
                BH_OWNS_BROWSER="1",
                BH_CLOSE_IDLE_TABS="1",
            ),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(
            res.stdout.strip(),
            "BU_NAME=google-chrome BU_CDP_WS=ws://127.0.0.1:39141/devtools/browser/test-guid",
        )
        bh_calls = [c for c in self._calls() if c["cmd"] == "browser-harness"]
        self.assertTrue(bh_calls)
        # Never runs --reload when no stale peer port was connected before attach.
        self.assertEqual([c for c in bh_calls if "--reload" in c["args"]], [])
        last = bh_calls[-1]
        self.assertEqual(last["BU_NAME"], "google-chrome")
        self.assertIsNone(last["BH_IDLE_EXIT"])
        self.assertIsNone(last["BH_IDLE_TIMEOUT"])
        self.assertIsNone(last["BH_OWNS_BROWSER"])
        self.assertIsNone(last["BH_CLOSE_IDLE_TABS"])

    def test_reloads_only_when_existing_daemon_is_connected_to_wrong_port(self):
        rt = self.home / ".config" / "browser-harness" / "runtime"
        (rt / "bu-google-chrome.pid").write_text('{"pid": 4242}')
        # First call: already connected only to 39141 -> zero --reload calls.
        res1 = subprocess.run([str(ATTACH_SCRIPT)], env=self._env(FAKE_DAEMON_PEERS="39141"), capture_output=True, text=True)
        self.assertEqual(res1.returncode, 0, res1.stderr)
        self.assertEqual([c for c in self._calls() if "--reload" in c.get("args", [])], [])

        # Second call: pre-check sees old port 99999, then after reload connects to 39141.
        state_file = self.root / "peer_port_state"
        state_file.write_text("99999", encoding="utf-8")
        _write_exe(
            self.bin_dir / "ss",
            f"""#!/usr/bin/env python3
import pathlib, sys
args = " ".join(sys.argv[1:])
if "-tlnpH" in args and ":39141" in args:
    print('0 128 127.0.0.1:39141 0.0.0.0:* users:(("chrome",pid=1111,fd=9))')
elif "-tnpH" in args:
    p = pathlib.Path({str(state_file)!r}).read_text().strip()
    if p:
        print(f'0 0 127.0.0.1:55000 127.0.0.1:{{p}} users:(("python3",pid=4242,fd=7))')
""",
        )
        orig_bh = (self.bin_dir / "browser-harness").read_text(encoding="utf-8")
        _write_exe(
            self.bin_dir / "browser-harness",
            orig_bh.replace(
                "if \"--reload\" in args:\n",
                f"if \"--reload\" in args:\n    pathlib.Path({str(state_file)!r}).write_text('39141')\n",
            ),
        )
        self.log_file.unlink(missing_ok=True)
        res2 = subprocess.run([str(ATTACH_SCRIPT)], env=self._env(), capture_output=True, text=True)
        self.assertEqual(res2.returncode, 0, res2.stderr)
        reloads = [c for c in self._calls() if "--reload" in c.get("args", [])]
        self.assertEqual(len(reloads), 1)

    def test_cachyos_minimal_path_finds_local_bin_and_google_chrome_stable(self):
        # Move browser-harness to ~/.local/bin (omitted from PATH on non-login CachyOS shells)
        # and expose only google-chrome-stable (Arch/CachyOS AUR package binary).
        local_bin = self.home / ".local" / "bin"
        local_bin.mkdir(parents=True, exist_ok=True)
        (self.bin_dir / "browser-harness").rename(local_bin / "browser-harness")
        (self.bin_dir / "google-chrome").unlink()
        chrome_flag = self.root / "chrome_launched"
        _write_exe(
            self.bin_dir / "google-chrome-stable",
            f"#!/usr/bin/env python3\nimport pathlib\npathlib.Path({str(chrome_flag)!r}).write_text('1')\n",
        )
        _write_exe(
            self.bin_dir / "ss",
            f"""#!/usr/bin/env python3
import pathlib, sys
args = " ".join(sys.argv[1:])
if "-tlnpH" in args and ":39141" in args and pathlib.Path({str(chrome_flag)!r}).exists():
    print('0 128 127.0.0.1:39141 0.0.0.0:* users:(("chrome",pid=1111,fd=9))')
elif "-tnpH" in args:
    print('0 0 127.0.0.1:55000 127.0.0.1:39141 users:(("python3",pid=4242,fd=7))')
""",
        )
        sys_bin = self.root / "sys-bin"
        sys_bin.mkdir(parents=True, exist_ok=True)
        for tool in ("bash", "sh", "env", "sed", "grep", "awk", "head", "sort", "rm", "mkdir", "cat", "seq", "sleep", "setsid", "python3"):
            resolved = shutil.which(tool)
            self.assertIsNotNone(resolved, f"Missing required system utility for test: {tool}")
            (sys_bin / tool).symlink_to(resolved)
        cachy_env = self._env(PATH=f"{self.bin_dir}:{sys_bin}")
        res = subprocess.run([str(ATTACH_SCRIPT)], env=cachy_env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(chrome_flag.exists())


class ChromeHarnessCliTests(HarnessFixture):
    def test_cli_exec_uses_persistent_daemon_isolates_owner_and_never_reloads(self):
        script = self.root / "job.py"
        script.write_text("# PRINT_ENV\nprint('hello')\n", encoding="utf-8")
        res1 = subprocess.run(
            [str(CLI_SCRIPT), "exec", str(script)],
            env=self._env(ANTIGRAVITY_CONVERSATION_ID="conv-123"),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res1.returncode, 0, res1.stderr)
        payload = json.loads(res1.stdout.strip().splitlines()[0])
        self.assertEqual(payload["BU_NAME"], "google-chrome")
        self.assertEqual(payload["BH_OWNER"], "conv-123")
        self.assertEqual(payload["BU_CDP_WS"], "ws://127.0.0.1:39141/devtools/browser/test-guid")

        # Warm second call with explicit --owner keeps daemon alive with zero --reload calls.
        self.log_file.unlink(missing_ok=True)
        res2 = subprocess.run(
            [str(CLI_SCRIPT), "exec", str(script), "--owner", "conv-456"],
            env=self._env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res2.returncode, 0, res2.stderr)
        payload2 = json.loads(res2.stdout.strip().splitlines()[0])
        self.assertEqual(payload2["BH_OWNER"], "conv-456")
        self.assertEqual(len(self._calls()), 1)
        self.assertEqual([c for c in self._calls() if "--reload" in c.get("args", [])], [])

    def test_cli_status_and_release_keep_daemon_alive(self):
        # Cold status before daemon exists reports healthy=false and exits 1 without starting daemon.
        cold = subprocess.run([str(CLI_SCRIPT), "status"], env=self._env(), capture_output=True, text=True)
        self.assertEqual(cold.returncode, 1)
        self.assertFalse(json.loads(cold.stdout)["healthy"])

        # Attach once, then status reports healthy=true.
        subprocess.run([str(ATTACH_SCRIPT)], env=self._env(), check=True, capture_output=True)
        warm = subprocess.run(
            [str(CLI_SCRIPT), "status", "--owner", "conv-123"],
            env=self._env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(warm.returncode, 0, warm.stderr)
        status_json = json.loads(warm.stdout)
        self.assertTrue(status_json["healthy"])
        self.assertEqual(status_json["daemon"], "google-chrome")
        self.assertEqual(status_json["owner"], "conv-123")

        # Release closes owner's unmarked tabs via release_tabs() without stopping the daemon.
        rel = subprocess.run(
            [str(CLI_SCRIPT), "release", "--owner", "conv-123"],
            env=self._env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(rel.returncode, 0, rel.stderr)
        self.assertTrue((self.home / ".config" / "browser-harness" / "runtime" / "bu-google-chrome.pid").exists())
        self.assertIn("release_tabs()", self._calls()[-1]["stdin"])
        self.assertEqual([c for c in self._calls() if "--reload" in c.get("args", [])], [])


class ChromeHarnessMcpTests(HarnessFixture):
    def _rpc_session(self, messages):
        stdin_data = "\n".join(json.dumps(m, separators=(",", ":")) for m in messages) + "\n"
        res = subprocess.run(
            [sys.executable, str(MCP_SCRIPT)],
            input=stdin_data,
            env=self._env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = [line for line in res.stdout.splitlines() if line.strip()]
        return [json.loads(line) for line in lines]

    def test_mcp_initialize_list_exec_status_release_and_error_handling(self):
        responses = self._rpc_session([
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "antigravity", "version": "1.0.0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "chrome_exec",
                    "arguments": {"code": "# PRINT_ENV", "owner": "mcp-conv-9", "timeout_s": 15},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "chrome_exec",
                    "arguments": {"code": "# FAKE_FAIL_EXEC", "owner": "mcp-conv-9"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "chrome_status", "arguments": {"owner": "mcp-conv-9"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "chrome_release", "arguments": {"owner": "mcp-conv-9"}},
            },
        ])
        # Notification produces no response, so 6 requests -> 6 responses.
        self.assertEqual([r["id"] for r in responses], [1, 2, 3, 4, 5, 6])

        init_res = responses[0]["result"]
        self.assertEqual(init_res["protocolVersion"], "2025-06-18")
        self.assertEqual(init_res["serverInfo"]["name"], "chrome-harness")
        self.assertIn("google-chrome", init_res["instructions"])

        tools = {t["name"]: t for t in responses[1]["result"]["tools"]}
        self.assertEqual(set(tools), {"chrome_exec", "chrome_status", "chrome_release"})

        exec_ok = responses[2]["result"]
        self.assertFalse(exec_ok.get("isError", False))
        exec_env = json.loads(exec_ok["content"][0]["text"].strip())
        self.assertEqual(exec_env["BU_NAME"], "google-chrome")
        self.assertEqual(exec_env["BH_OWNER"], "mcp-conv-9")

        exec_err = responses[3]["result"]
        self.assertTrue(exec_err["isError"])
        self.assertIn("simulated error", exec_err["content"][0]["text"])

        status_ok = responses[4]["result"]
        self.assertFalse(status_ok.get("isError", False))
        self.assertTrue(json.loads(status_ok["content"][0]["text"])["healthy"])

        rel_ok = responses[5]["result"]
        self.assertFalse(rel_ok.get("isError", False))
        self.assertTrue((self.home / ".config" / "browser-harness" / "runtime" / "bu-google-chrome.pid").exists())


class AgentHelpersTests(unittest.TestCase):
    def _load_helpers_with_stub(self):
        import importlib.util
        import types

        bh_pkg = types.ModuleType("browser_harness")
        bh_helpers = types.ModuleType("browser_harness.helpers")
        state = {"polls": 0, "clicks": [], "keys": [], "cdp": [], "input_val": "old"}

        def fake_js(expr):
            if "POLL_READY" in expr:
                state["polls"] += 1
                return {"ready": True} if state["polls"] >= 3 else None
            if "NEVER_READY" in expr:
                return False
            if "getBoundingClientRect" in expr:
                if "missing" in expr:
                    return None
                return {"x": 120.0, "y": 240.0, "w": 80.0, "h": 30.0}
            if "dispatchEvent(new Event('input'" in expr:
                return state["input_val"]
            return True

        def fake_cdp(method, **kwargs):
            state["cdp"].append((method, kwargs))
            if method == "Accessibility.getFullAXTree":
                return {
                    "nodes": [
                        {"nodeId": "1", "ignored": True, "role": {"value": "button"}, "name": {"value": "Save Target"}},
                        {
                            "nodeId": "2",
                            "backendDOMNodeId": 99,
                            "ignored": False,
                            "role": {"value": "button"},
                            "name": {"value": "Save Target"},
                            "value": {"value": ""},
                        },
                        {
                            "nodeId": "3",
                            "backendDOMNodeId": 100,
                            "ignored": False,
                            "role": {"value": "textbox"},
                            "name": {"value": "Target Amount"},
                            "value": {"value": "50.12"},
                        },
                    ]
                }
            if method == "Browser.getVersion":
                return {"userAgent": "Mozilla/5.0 (X11; Linux x86_64)"}
            if method == "Input.dispatchKeyEvent" and kwargs.get("key") == "Backspace":
                state["input_val"] = ""
            return {}

        def fake_click(x, y, button="left", clicks=1):
            state["clicks"].append((x, y, button, clicks))

        def fake_press(key, modifiers=0):
            state["keys"].append((key, modifiers))
            if key == "Backspace":
                state["input_val"] = ""
            elif len(key) == 1:
                state["input_val"] += key

        bh_helpers.js = fake_js
        bh_helpers.cdp = fake_cdp
        bh_helpers.click_at_xy = fake_click
        bh_helpers.press_key = fake_press
        bh_helpers._select_all_modifier = lambda: 2
        bh_pkg.helpers = bh_helpers

        prev_pkg = sys.modules.get("browser_harness")
        prev_hlp = sys.modules.get("browser_harness.helpers")
        sys.modules["browser_harness"] = bh_pkg
        sys.modules["browser_harness.helpers"] = bh_helpers
        try:
            spec = importlib.util.spec_from_file_location("test_agent_helpers", AGENT_HELPERS)
            self.assertIsNotNone(spec)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod, state
        finally:
            if prev_pkg is None:
                sys.modules.pop("browser_harness", None)
            else:
                sys.modules["browser_harness"] = prev_pkg
            if prev_hlp is None:
                sys.modules.pop("browser_harness.helpers", None)
            else:
                sys.modules["browser_harness.helpers"] = prev_hlp

    def test_exports_only_intended_public_helpers_and_drives_polling_ax_click_and_input(self):
        mod, state = self._load_helpers_with_stub()
        exported = {name for name in vars(mod) if not name.startswith("_")}
        self.assertEqual(exported, {"wait_until", "ax_find", "click_selector", "replace_input_text"})

        self.assertEqual(mod.wait_until("window.POLL_READY", timeout=1.0, poll=0.005), {"ready": True})
        with self.assertRaises(TimeoutError):
            mod.wait_until("window.NEVER_READY", timeout=0.03, poll=0.005)

        btns = mod.ax_find(role="button", name="save")
        self.assertEqual(btns, [{"nodeId": "2", "backendDOMNodeId": 99, "role": "button", "name": "Save Target", "value": ""}])

        val = mod.replace_input_text("input[aria-label='Target Amount']", "140.00", submit_key="Tab", timeout=0.5)
        self.assertEqual(val, "140.00")
        self.assertEqual(state["clicks"], [(120.0, 240.0, "left", 1)])
        self.assertEqual([k for k, _m in state["keys"]], ["Backspace", "1", "4", "0", ".", "0", "0", "Tab"])


if __name__ == "__main__":
    unittest.main()
