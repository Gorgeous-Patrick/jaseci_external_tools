set -euC
umask 077
cd "$(dirname "$0")/../../.."
F=reproduction/visitweave-full-20261228
H=project-notes/measurements/visitweave-full-20261228
B=reproduction/visitweave-dbridge-round2-20261228
mkdir -p project-notes/measurements/visitweave-dbridge-round2-20261228
for script in "$F/protocol_fresh.py" "$F/fresh.py" "$B/fresh.py"; do
 out=project-notes/measurements/$(basename "$(dirname "$script")")
 pre=restore
 if [[ $script = */protocol_fresh.py ]]; then pre=protocol-restore; fi
 for app in jdrive openfga_check; do
   python3 -B -c 'import pathlib,json; j=json.load(open("project-notes/measurements/visitweave-full-20261228/user-hold-q27.json")); s=pathlib.Path("/proc/%s/stat"%j["controller"]).read_text().split();assert s[2]=="T" and s[21]==j["ticks"]'
   log="$out/$pre-$app.log"
   if ! test -f "$log"; then
     python3 -Bu "$script" "$app" >"$log" 2>&1 &
     pid=$!
     echo "$(date -Is) $script $app $pid $log" >> "$H/restores.log"
     rc=0; wait $pid || rc=$?
     echo "$(date -Is) $pid exit $rc" >> "$H/restores.log"
     if ((rc)); then tail -c 550 "$log"; exit "$rc"; fi
   fi
   python3 -B -c 'import sys,json; d=json.loads(open(sys.argv[1]).read().splitlines()[-1]);assert d["passed"] and d["destination"].split("/")[-1] in open(sys.argv[2]).read();print(d["destination"])' "$log" "$script"
 done
done
