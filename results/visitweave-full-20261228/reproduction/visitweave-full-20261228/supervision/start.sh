#!/bin/bash
set -euC
umask 077
cd "$(dirname "$0")/../../.."
F=reproduction/visitweave-full-20261228
O=project-notes/measurements/visitweave-full-20261228
export PYTHONDONTWRITEBYTECODE=1
export NODE_PATH="$PWD/reproduction/visitweave-reformulator-20261211/js/node_modules"
export PGBIN="$HOME/.cache/jac/pg/dist/linux-amd64-18.6.0/bin"
[[ "$1" =~ ^[[:alnum:]]+$ ]]
rc=0
python3 -Bu "$F/supervision/continue.py" "$1" > "$O/round-$1.log" 2>&1 || rc=$?
echo "$rc" > "$O/round-$1.exit"
exit "$rc"
