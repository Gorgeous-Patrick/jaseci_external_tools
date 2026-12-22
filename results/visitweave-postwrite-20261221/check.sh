#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
scratch=$(mktemp -d /tmp/vw-post4-check.XXXXXXXX)
echo "Scratch $scratch"
python3 -B prepare.py "$scratch"
