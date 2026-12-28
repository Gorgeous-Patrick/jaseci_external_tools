#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
F=reproduction/visitweave-full-20261228
B=reproduction/visitweave-dbridge-round2-20261228
H=project-notes/measurements/visitweave-full-20261228
tag=${1:?fresh run tag needed}
[[ "$tag" =~ ^[a-zA-Z0-9]+$ ]]
exec 8>"$H/supplement-controller.lock"
flock -n 8
export PYTHONDONTWRITEBYTECODE=1
export NODE_PATH="$PWD/reproduction/visitweave-reformulator-20261211/js/node_modules"
export PGBIN="$HOME/.cache/jac/pg/dist/linux-amd64-18.6.0/bin"
unset VW28_RW JAC_BIND_LOGIN_ROOT VW_DIAG_BOUND_LOGIN
run_stage(){
    local name=$1 pid code=0
    shift
    local file="$H/supp-$name-$tag.log"
    test ! -f "$file"
    python3 -Bu "$@" > "$file" 2>&1 &
    pid=$!
    echo "$(date -Is) begin $name pid=$pid $file $*" >> "$H/supp-steps.log"
    wait "$pid" || code=$?
    echo "$(date -Is) end $name code=$code" >> "$H/supp-steps.log"
    if (( code )); then tail -16 "$file"|cut -c1-255; exit "$code"; fi
}
trap 'echo "$(date -Is) controller $tag exit=$?" >> "$H/supp-steps.log"' EXIT
python3 -B - "$H" <<'PY'
import hashlib,json,sys,os
from pathlib import Path
h=Path(sys.argv[1])
r=json.loads((h/'round.jsonl').read_text().splitlines()[-1]);assert r['stage']=='main-complete' and r['exit_code']==0
old=json.loads((h.parent/'visitweave-full-20261227b/user-hold-q27.json').read_bytes())
p=Path(f"/proc/{old['controller']}/stat")
if p.exists():
 st=p.read_text().split()
 assert st[21]!=old['ticks'] or st[2]=='T'
s=h.parent/'visitweave-menu-single-20261227'/'snapshot'/'files.json'
assert hashlib.sha256(s.read_bytes()).hexdigest()=='ac94e56a7b44c01809ef97f58591aad6161793d78c01dc800b609d9ef3f297b2'
for ref in json.loads(s.read_bytes()):assert hashlib.sha256(Path(ref['path']).read_bytes()).hexdigest()==ref['sha256']
PY
if [[ ! -f "$H/supplement/schedule-v2.json" ]]; then run_stage plan "$F/supp.py" plan; fi
for app in jdrive openfga_check; do
    if [[ ! -f "$H/supp-restore-$app.log" ]]; then
        run_stage "image-$app" "$F/supp_fresh.py" "$app"
        cp -n "$H/supp-image-$app-$tag.log" "$H/supp-restore-$app.log"
    fi
    python3 -B - "$H/supp-restore-$app.log" "$F/supp_fresh.py" <<'PY'
from pathlib import Path
import sys,json
j=json.loads(Path(sys.argv[1]).read_text().splitlines()[-1]);assert j['passed'] and Path(j['destination']).name in Path(sys.argv[2]).read_text()
PY
done
run_stage capture "$F/supp.py" run "$tag"
if [[ ! -f "$H/supp-fold-1/complete.json" ]]; then run_stage fold "$F/supp_results.py" "$H/supp-fold-1"; fi
run_stage addon "$B/addon.py" go "$tag"
run_stage review "$B/review.py" fetch
run_stage finish "$B/finish.py"
