#!/usr/bin/env bash
# Attach one persistent browser-harness daemon (BU_NAME=google-chrome) to the user's normal Google Chrome
# profile and print its command prefix. Concurrent sessions share that single approved Chrome connection
# and isolate their tabs with BH_OWNER.
#
# Usage: attach-chrome.sh [daemon-name]
set -euo pipefail

name="${1:-google-chrome}"
if [[ ! "$name" =~ ^[A-Za-z0-9_-]{1,64}$ ]]; then
  printf 'Invalid daemon name: %s\n' "$name" >&2
  exit 2
fi
if [[ -n "${BH_RUNTIME_DIR:-}" ]]; then
  printf 'Unset BH_RUNTIME_DIR. It gives every named daemon the same pid file.\n' >&2
  exit 2
fi

# Never let caller environment variables put an idle-exit timer on the user's Chrome session.
unset BH_IDLE_EXIT BH_IDLE_TIMEOUT BH_OWNS_BROWSER BH_CLOSE_IDLE_TABS

case ":${PATH:-}:" in
  *":$HOME/.local/bin:"*) ;;
  *) PATH="${PATH:+$PATH:}$HOME/.local/bin"; export PATH ;;
esac

bh_home="${BH_HOME:-${BROWSER_HARNESS_HOME:-${XDG_CONFIG_HOME:-$HOME/.config}/browser-harness}}"
probe_file="$bh_home/runtime/.write-probe.$$"
if ! mkdir -p "$bh_home/runtime" "$bh_home/tmp" 2>/dev/null || ! (: > "$probe_file") 2>/dev/null; then
  printf 'Cannot write to %s (read-only or sandboxed filesystem). Use the chrome-harness MCP tools (chrome_exec, chrome_status, chrome_release) or rerun outside the terminal sandbox.\n' "$bh_home" >&2
  exit 1
fi
rm -f "$probe_file"

trap 'status=$?; [[ $status -eq 0 ]] || printf "To retry the persistent Chrome daemon, run: attach-chrome.sh %s\n" "$name" >&2' EXIT

active_port_file="${CHROME_ACTIVE_PORT_FILE:-$HOME/.config/google-chrome/DevToolsActivePort}"
pid_file="$bh_home/runtime/bu-${name}.pid"
sock_file="$bh_home/runtime/bu-${name}.sock"

chrome_owns_port() {
  ss -tlnpH "sport = :$1" 2>/dev/null | grep -q '(("chrome",'
}

live_port() {
  [[ -r "$active_port_file" ]] || return 1
  local port
  port="$(sed -n 1p "$active_port_file")"
  [[ -n "$port" ]] && chrome_owns_port "$port" && printf '%s\n' "$port"
}

daemon_peer_ports() {
  local pid
  [[ -r "$pid_file" ]] || return 0
  pid="$(grep -oE '[0-9]+' "$pid_file" | head -n1 || true)"
  [[ -n "$pid" ]] || return 0
  ss -tnpH state established 2>/dev/null | awk -v tag="pid=${pid}," 'index($0, tag) { n = split($4, a, ":"); print a[n] }'
}

connected_only_to() {
  local ports
  ports="$(daemon_peer_ports | sort -u)"
  [[ "$ports" == "$1" ]]
}

if ! grep -q '"enabled"[[:space:]]*:[[:space:]]*false' "$bh_home/telemetry.json" 2>/dev/null; then
  if browser-harness telemetry status 2>/dev/null | grep -q '"enabled": true'; then
    browser-harness telemetry disable >/dev/null
  fi
fi

if ! live_port >/dev/null; then
  chrome_bin="$(command -v google-chrome || command -v google-chrome-stable || true)"
  if [[ -z "$chrome_bin" ]]; then
    printf 'Neither google-chrome nor google-chrome-stable was found on PATH.\n' >&2
    exit 1
  fi
  setsid "$chrome_bin" >/dev/null 2>&1 &
  for _ in $(seq 1 100); do
    live_port >/dev/null && break
    sleep 0.2
  done
fi

port="$(live_port)" || {
  printf 'Google Chrome is not listening on the port in %s. Enable chrome://inspect/#remote-debugging in Google Chrome.\n' "$active_port_file" >&2
  exit 1
}
ws="ws://127.0.0.1:${port}$(sed -n 2p "$active_port_file")"

peers="$(daemon_peer_ports | sort -u)"
if [[ "$peers" == "$port" && ( -S "$sock_file" || -e "$sock_file" ) ]]; then
  if BU_NAME="$name" BU_CDP_WS="$ws" BH_UPDATE_CHECK=0 browser-harness doctor --json --require-existing-daemon >/dev/null 2>&1; then
    printf 'BU_NAME=%s BU_CDP_WS=%s\n' "$name" "$ws"
    exit 0
  fi
fi

# Restart only when an existing daemon is actively connected to a different or stale port,
# never when no peer socket exists yet (which would kill a parked Allow handshake).
if [[ -n "$peers" && "$peers" != "$port" ]]; then
  BU_NAME="$name" browser-harness --reload >/dev/null 2>&1 || true
fi
BU_NAME="$name" BU_CDP_WS="$ws" BH_UPDATE_CHECK=0 browser-harness <<<'cdp("Browser.getVersion")' >/dev/null

# Vivaldi also reports a Chrome/ product string, so verify the daemon's established peer port.
if ! connected_only_to "$port"; then
  printf 'The browser-harness daemon %s is not connected only to Google Chrome on port %s.\n' "$name" "$port" >&2
  exit 1
fi

printf 'BU_NAME=%s BU_CDP_WS=%s\n' "$name" "$ws"
