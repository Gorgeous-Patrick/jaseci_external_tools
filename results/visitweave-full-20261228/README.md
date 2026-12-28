# VisitWeave · 2026-12-28

Research checkpoint for the 21-workload main study and its supplemental follow-up. The [main measurements and offline checks](https://github.com/Gorgeous-Patrick/TTG-VLDB/tree/6d3f8be513b622823a28c2ca65d42813b6d307fb/evidence/2026-12-28-full) are separate from this source checkpoint.

Jac revision e1ce9e3857043c833e945afd9985ec467c9b7209 records the source changes that were uncommitted on c470832bff05c1cea1294c201362fc83bbcf8a65 at freeze time. The experiment continues to use the same snapshot, with its original manifest identity and the Dec 28 overlay. See runtime-sha256.txt and reproduction/visitweave-full-20261228/binding.py. Preserved baseline revision labels are historical. The single-transaction read-only root path is separate from opt-in bound login. The latter is disabled.

The script paths assume the original measurement workspace. Place reproduction/ at its root. See reproduction/visitweave-full-20261228/README.md. This is an archival checkpoint, dependent on local database images, previous framework code, private run manifests and test identities. Credentials, host logs and database copies are excluded. Both stages are closed. The follow-up used supervision/supplement.sh on the same runtime snapshot.

The snapshot differs from that clean Jac commit in six files. In a separate clean checkout of the recorded revision, apply `git apply /path/to/snapshot.patch` from its root, then run `sha256sum -c /path/to/runtime-sha256.txt`. This reconstructs the hashed compiler/runtime source set. Preserve the overlay scripts byte-for-byte, including trailing blank lines. No current working tree is substituted during the study.

## Completed round

The [combined evidence](https://github.com/Gorgeous-Patrick/TTG-VLDB/tree/09ff81f582b04f87a5f42ce49e173ceba7b60735/evidence/2026-12-28-full) contains 1,279 primary and 432 supplemental receipts. Run `python3 -B verify.py` inside that evidence directory. From the same directory in a checkout containing the paper scripts, run `python3 -B rebuild.py NEW_OUTPUT_DIR` to regenerate the plots. The supplemental comparison has six series, including both Adaptive and Assume One. It measures client protocol time without a separate HTTP latency campaign. The supplemental README distinguishes independent runs, reused primary measurements and unchanged-program aliases.

To recreate the evidence package from the original measurement workspace, use `python3 -B reproduction/visitweave-full-20261228/supervision/supp_packet.py /path/to/paper-worktree NEW_DIR_NAME` at the workspace root. This packaging step requires the primary-only evidence at paper revision 6d3f8be513b622823a28c2ca65d42813b6d307fb, the previous round's plotting and verification templates, and the closed local measurement archives. Only code templates carry over from the previous round. A post-run correction to describe.py fixes the report date without changing the measurements.
