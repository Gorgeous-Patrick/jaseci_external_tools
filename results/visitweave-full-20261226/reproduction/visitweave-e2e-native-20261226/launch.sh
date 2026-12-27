#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")/../.."
N=reproduction/visitweave-e2e-native-20261226
Y=project-notes/measurements/visitweave-e2e-native-20261226
export PYTHONDONTWRITEBYTECODE=1
export NODE_PATH="$PWD/reproduction/visitweave-reformulator-20261211/js/node_modules"
export PGBIN="$HOME/.cache/jac/pg/dist/linux-amd64-18.6.0/bin"
[[ "$1" =~ ^[[:alnum:]]+$ ]]
set -C
exec python3 -B -u "$N/supervision/watch.py" "$1" > "$Y/$1-supervisor.log" 2>&1
