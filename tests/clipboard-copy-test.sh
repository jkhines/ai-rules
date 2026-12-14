#!/usr/bin/env bash
# Runs skills/clipboard/scripts/copy.sh with stub clipboard tools and a file in place of the SSH terminal.
set -euo pipefail

SCRIPT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/skills/clipboard/scripts/copy.sh"
WORK="$(mktemp -d)"
cleanup() {
    if [ -f "$WORK/wl-copy.pid" ]; then
        kill "$(cat "$WORK/wl-copy.pid")" 2>/dev/null || true
    fi
    rm -rf "$WORK"
}
trap cleanup EXIT
FAILURES=0

fail() {
    echo "FAIL: $1"
    FAILURES=$((FAILURES + 1))
}

mkdir -p "$WORK/bin"
cat > "$WORK/bin/wl-copy" <<EOF
#!/usr/bin/env bash
cat > "$WORK/wl-copy.out"
if [ "\${KEEP_SERVING:-0}" = "1" ]; then
    sleep 30 >/dev/null 2>&1 &
    echo \$! > "$WORK/wl-copy.pid"
fi
EOF
chmod +x "$WORK/bin/wl-copy"

TEXT=$'  Fee  fi fo fum \t\n \t \n    $HOME `x`  '
EXPECTED=$'Fee  fi fo fum\n\n  $HOME `x`'
EXPECTED_OSC=$'\e]52;c;'"$(printf '%s' "$EXPECTED" | base64 | tr -d '\n')"$'\a'

run() {
    env -u SSH_CONNECTION -u SSH_TTY -u WAYLAND_DISPLAY -u DISPLAY PATH="$WORK/bin:/usr/bin:/bin" "$@" \
        bash "$SCRIPT" > "$WORK/stdout" 2> "$WORK/stderr" <<< "$TEXT"
}

# A local Wayland session gets the text through wl-copy, without the newline that the heredoc adds.
rm -f "$WORK/wl-copy.out"
run WAYLAND_DISPLAY=wayland-1 || fail "local Wayland copy exited with an error"
cmp -s "$WORK/wl-copy.out" <(printf '%s' "$EXPECTED") || fail "wl-copy did not receive the trimmed text with relative indentation intact"

# A forked Linux clipboard server must leave the command's process group so harness cleanup does not clear the clipboard.
if command -v setsid >/dev/null 2>&1; then
    rm -f "$WORK/wl-copy.out" "$WORK/wl-copy.pid" "$WORK/cmd.pgid"
    setsid -w bash -c '
        echo $$ > "$1/cmd.pgid"
        env -u SSH_CONNECTION -u SSH_TTY -u DISPLAY PATH="$1/bin:/usr/bin:/bin" WAYLAND_DISPLAY=wayland-1 KEEP_SERVING=1 \
            bash "$2" > "$1/stdout" 2> "$1/stderr" <<< "$3"
    ' _ "$WORK" "$SCRIPT" "$TEXT" || fail "Wayland copy under a fresh session exited with an error"
    cmd_pgid="$(cat "$WORK/cmd.pgid")"
    kill -TERM -- "-$cmd_pgid" 2>/dev/null || true
    sleep 0.1
    if [ ! -f "$WORK/wl-copy.pid" ] || ! kill -0 "$(cat "$WORK/wl-copy.pid")" 2>/dev/null; then
        fail "wl-copy background server died when the command process group was terminated"
    fi
fi

# An SSH session writes OSC 52 to its terminal, so the clipboard of the machine the user types on gets the text.
rm -f "$WORK/wl-copy.out"
: > "$WORK/tty"
run SSH_CONNECTION="10.0.0.1 1 10.0.0.2 22" SSH_TTY="$WORK/tty" WAYLAND_DISPLAY=wayland-1 \
    || fail "SSH copy exited with an error"
cmp -s "$WORK/tty" <(printf '%s' "$EXPECTED_OSC") || fail "the SSH terminal did not receive the OSC 52 sequence"
[ ! -e "$WORK/wl-copy.out" ] || fail "the SSH copy also filled the remote Wayland clipboard"
grep -qx "Copied ${#EXPECTED} characters to the local clipboard through the SSH terminal." "$WORK/stdout" \
    || fail "the SSH copy did not report its character count"

# An SSH session without a terminal cannot carry OSC 52, so the script stops with an error.
if run SSH_CONNECTION="10.0.0.1 1 10.0.0.2 22"; then
    fail "SSH copy without a terminal exited successfully"
fi
grep -q "SSH_TTY" "$WORK/stderr" || fail "the error for an SSH session without a terminal does not name SSH_TTY"

if [ "$FAILURES" -eq 0 ]; then
    echo "All clipboard copy tests passed."
else
    exit 1
fi
