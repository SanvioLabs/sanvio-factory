#!/bin/sh
# Runs a hook's Python script with a Python that works, for the commands in .claude/settings.json and
# .githooks/pre-commit:  sh .claude/hooks/python.sh [--closed | --tell | --which] script.py [args...]
#
# On Windows, python.org's Python installs no python3, and python3 is then the Microsoft Store's alias, which
# prints "Python was not found" and exits 49. A hook that exits anything but 2 doesn't stop a tool call, so a
# guard started as python3 there let every call through unchecked. There this tries python, then python3, then
# py -3, and runs the script with the first that starts and is 3.9 or newer: python first, as python.org installs
# it, so the usual machine starts one Python to check and none of the Store's aliases. Elsewhere it runs
# python3, as the hooks always have, when python3 is on PATH. The choice isn't cached: a file naming the Python
# would let whatever can write it choose what runs as the guard.
#
# With none:  --closed (the guard, the pre-commit gate) exits 2, which refuses the tool call or fails the
# commit;  --tell (session start) says so on stdout and exits 0;  otherwise it exits 0 and says nothing.
# --which prints the Python it would use, for scripts/check_setup.py, and exits 1 when there's none.
# Shell builtins only, so a test can give it a PATH holding nothing but stand-ins.
# From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory

mode=
case "$1" in
  --closed|--tell|--which) mode=$1; shift ;;
esac

works() {
  "$@" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1
}

found=
if [ "$OS" != "Windows_NT" ] && command -v python3 >/dev/null 2>&1; then
  found=python3
elif works python; then
  found=python
elif works python3; then
  found=python3
elif works py -3; then
  found="py -3"
fi

if [ "$mode" = "--which" ]; then
  [ -n "$found" ] && { echo "$found"; exit 0; }
  exit 1
fi

if [ -n "$found" ]; then
  exec $found "$@"
fi

why="No Python 3.9 or newer runs here (python, python3 and py -3 were tried), so the factory's hooks can't run."
fix="Install Python from python.org, then run python scripts/check_setup.py. On Windows, if python3 is the \
Microsoft Store's alias, turn it off in Settings > Apps > Advanced app settings > App execution aliases."
case "$mode" in
  --closed)
    echo "Refused: $why The guard is one of them, so no tool call runs unchecked. $fix" >&2
    exit 2 ;;
  --tell)
    echo "$why The guard can't run, so every tool call will be refused. Say so before any work. $fix"
    exit 0 ;;
esac
exit 0
