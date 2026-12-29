#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
INSTALL_PY="$SCRIPT_DIR/install.py"

if command -v python3 >/dev/null 2>&1; then
  exec python3 -B "$INSTALL_PY" ${1+"$@"}
elif command -v python >/dev/null 2>&1; then
  exec python -B "$INSTALL_PY" ${1+"$@"}
elif command -v uv >/dev/null 2>&1; then
  exec uv run python -B "$INSTALL_PY" ${1+"$@"}
else
  echo "Error: Python 3.9+ not found (tried: python3, python, uv)." >&2
  exit 1
fi
