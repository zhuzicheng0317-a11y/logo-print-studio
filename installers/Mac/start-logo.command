#!/bin/bash
set -e
cd "$(dirname "$0")/../workstation"
if ! command -v brew >/dev/null 2>&1; then
  for p in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [ -x "$p" ]; then eval "$("$p" shellenv)"; break; fi
  done
fi
if ! command -v brew >/dev/null 2>&1; then
  echo "Install Homebrew and see Mac/README.txt."; read -r -p "Press Enter to close"; exit 1
fi
if ! brew list --versions potrace >/dev/null 2>&1 || ! brew list --versions cairo >/dev/null 2>&1; then
  brew install potrace cairo
fi
POT_DIR="$(brew --prefix potrace)/lib"
CAIRO_DIR="$(brew --prefix cairo)/lib"
export POTRACE_LIBRARY="$POT_DIR/libpotrace.dylib"
export DYLD_FALLBACK_LIBRARY_PATH="$CAIRO_DIR:$(brew --prefix)/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
if [ ! -x .venv/bin/python ]; then
  if ! command -v python3.12 >/dev/null 2>&1; then brew install python@3.12; fi
  "$(brew --prefix python@3.12 2>/dev/null || true)/bin/python3.12" -m venv .venv || python3.12 -m venv .venv
fi
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
exec .venv/bin/python -u scripts/launch_local.py
