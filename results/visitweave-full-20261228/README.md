# VisitWeave · 2026-12-28

Research checkpoint for the 21-workload main study and its supplemental follow-up. The [main measurements and offline checks](https://github.com/Gorgeous-Patrick/TTG-VLDB/tree/6d3f8be513b622823a28c2ca65d42813b6d307fb/evidence/2026-12-28-full) are separate from this source checkpoint.

Jac revision e1ce9e3857043c833e945afd9985ec467c9b7209 records the source changes that were uncommitted on c470832bff05c1cea1294c201362fc83bbcf8a65 at freeze time. The experiment continues to use the same snapshot, with its original manifest identity and the Dec 28 overlay. See runtime-sha256.txt and reproduction/visitweave-full-20261228/binding.py. Preserved baseline revision labels are historical. The single-transaction read-only root path is separate from opt-in bound login. The latter is disabled.

The script paths assume the original measurement workspace. Place reproduction/ at its root. See reproduction/visitweave-full-20261228/README.md. This is an archival checkpoint, dependent on local database images, previous framework code, private run manifests and test identities. Credentials, host logs and database copies are excluded. The primary run has already completed. Use supervision/supplement.sh only for the follow-up. Do not infer completion from this pre-run checkpoint.

The snapshot differs from that clean Jac commit in six files. In a separate clean checkout of the recorded revision, apply `git apply /path/to/snapshot.patch` from its root, then run `sha256sum -c /path/to/runtime-sha256.txt`. This reconstructs the hashed compiler/runtime source set. Preserve the overlay scripts byte-for-byte, including trailing blank lines. No current working tree is substituted during the study.
