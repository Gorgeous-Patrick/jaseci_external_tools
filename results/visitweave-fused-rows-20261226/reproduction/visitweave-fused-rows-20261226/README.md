# Node payload projection trial

The only candidate implementation is [inline_rows.py](inline_rows.py). Install it last in a separate business process after the frozen Jac, post4, Atlas, native checkpoint and E2E installers. It patches the two Python call sites in that process. No deployment is required to recover the control. Omit the installer.

The data statement remains an ordered, limited set of certified paths. For the two supported families, the inner target table already supplies the identity, dispatch type, module and JSON. Append seven fields from that same row. Preserve every edge occurrence. Use one object per node per result and feed its decoded JSON to the unmodified validator. Preserve the outer marker and worker setup for the existing protocol driver. Exclude adjacency expansion, typed-edge payloads and single-rule output-tree closure. The text matcher is deliberately conservative and pinned to this experiment. A permanent implementation should generate the projection from the compiler descriptor, with a versioned decoder contract.

## Local checks

From the workspace root using the same experiment checkout and private SQL shape archives

```sh
K=reproduction/visitweave-fused-rows-20261226
python3 -B "$K/test_inline.py"
python3 -B "$K/test_differential.py"
python3 -B "$K/sanity.py" check
```

The pure recursive regression replay loads the exact frozen validator via importlib. It requires equal groups and source types on success and rejection on both sides for negative tests. Diagnostics can reject malformed duplicate rows earlier, so only the original message is passed to the test's regex assertion.

## Short test

These are lab-only commands. They require the original authenticated, dedicated, stopped restores, an unchanged sealed plan, the same suspended formal controller, a free controller lock, the original Node dependencies and PostgreSQL tools. Never use a shared database. The existing results are immutable. Use a fresh study directory for another round. The runner resumes matching receipts in the same study.

```sh
umask 077
export NODE_PATH="$PWD/reproduction/visitweave-reformulator-20261211/js/node_modules"
export PGBIN="$HOME/.cache/jac/pg/dist/linux-amd64-18.6.0/bin"
python3 -B "$K/plan_probe.py" plans2
python3 -B "$K/sanity.py" run trial1
python3 -B "$K/controls.py"
python3 -B "$K/protocol_from_events.py"
python3 -B "$K/containment.py"
python3 -B "$K/effects.py"
python3 -B "$K/compare.py" --save
python3 -B "$K/verify_evidence.py"
python3 -B "$K/boundary.py" boundary1
python3 -B "$K/protocol.py" diag1 openmrs_concept_set base fast
python3 -B "$K/client_fold.py" diag1 openmrs_concept_set-base-fast
```

The first plan probe (plans1) was an intermediate SQL-only check before retaining the outer materialization prefix. Only plans2 corresponds to the installed candidate. The protocol event extraction reads the original server logs on the host. Its compact per-request intervals and request counts are retained in the study output. Detailed receive-byte counting needs the separate diagnostic process. Do not mix its HTTP measurements into the E2E results.
