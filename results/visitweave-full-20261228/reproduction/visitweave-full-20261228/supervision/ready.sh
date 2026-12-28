set -euC
umask 077
cd "$(dirname "$0")/../../.."
H=project-notes/measurements/visitweave-full-20261228
F=reproduction/visitweave-full-20261228
# Never overlap cold archive I/O with timing.
for i in {1..240}; do
  if grep -Eq ' exit [1-9]' "$H/restores.log"; then exit 1; fi
  if [[ $(grep -c ' exit 0$' "$H/restores.log") == 6 ]]; then
    cd "$H"
    sha256sum -c plan.sha256
    cd - >/dev/null
    exec bash "$F/supervision/start.sh" "$1"
  fi
  sleep 10
done
exit 2
