#!/usr/bin/env bash
set -euo pipefail

content="$(python3 -I -c '
import sys, textwrap

lines = (line.rstrip() for line in sys.stdin)
print(textwrap.dedent("\n".join(lines)).strip("\n"), end="")
')"

if [ -n "${SSH_CONNECTION:-}" ]; then
    if [ -z "${SSH_TTY:-}" ]; then
        echo "This SSH session has no terminal (SSH_TTY is unset), so OSC 52 cannot reach the local clipboard. Connect with ssh -t." >&2
        exit 1
    fi
    printf '\033]52;c;%s\a' "$(printf '%s' "$content" | base64 | tr -d '\n')" > "$SSH_TTY" # The agent's shell has no terminal of its own, so the sequence goes to the SSH session's terminal, which passes it to the local terminal emulator.
    printf 'Copied %d characters to the local clipboard through the SSH terminal.\n' "${#content}"
    exit 0
fi

if [ -n "${WAYLAND_DISPLAY:-}" ] && command -v wl-copy >/dev/null 2>&1; then
    printf '%s' "$content" | wl-copy >/dev/null 2>&1 # Linux clipboard tools stay running to serve the copy, so closing their output lets the shell return.
elif [ -n "${DISPLAY:-}" ] && command -v xclip >/dev/null 2>&1; then
    printf '%s' "$content" | xclip -selection clipboard >/dev/null 2>&1
elif [ -n "${DISPLAY:-}" ] && command -v xsel >/dev/null 2>&1; then
    printf '%s' "$content" | xsel --clipboard --input >/dev/null 2>&1
elif command -v pbcopy >/dev/null 2>&1; then
    printf '%s' "$content" | pbcopy
elif command -v clip.exe >/dev/null 2>&1; then
    printf '%s' "$content" | clip.exe
else
    echo "No clipboard tool found. Install wl-clipboard, xclip, or xsel." >&2
    exit 1
fi

printf 'Copied %d characters.\n' "${#content}"
