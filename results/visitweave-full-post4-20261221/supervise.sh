#!/bin/bash
set -eCu
umask 077
cd "$(dirname "$0")"
H="$(realpath ../../project-notes/measurements/$(basename "$PWD"))"
tag=${1:?new run label}
[[ "$tag" =~ ^[a-z0-9]+$ ]]
echo $$ > "$H/controller-$tag.pid"
date -Is > "$H/start-$tag.txt"
trap 'rc=$?; echo $rc > "$H/chain-$tag.exit"; date -Is > "$H/end-$tag.txt"' EXIT
for app in jdrive openfga_check; do
    python3 -B - "$H/restore-$app.log" <<'PY'
import json,pathlib,sys
r=json.loads(pathlib.Path(sys.argv[1]).read_text().splitlines()[-1])
assert r['passed'] and r['destination'].endswith('/restore-data-full-post4-20261221')
PY
done
sha256sum *.py *.sh "$H"/{e2e17-v4,remaining-v5,supplement/schedule-v2}.json > "$H/source-$tag.sha256"
python3 -B chain.py "$tag" > "$H/chain-$tag.log" 2>&1
sha256sum -c --quiet "$H/source-$tag.sha256"
