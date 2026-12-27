# Native single-Access checkpoint E2E round

This is a new E2E-only capture. It does not resume the paused key-only round.
The frozen 2026-12-25 workload descriptors, pilot and main schedules are unchanged.
The first 32 processes exercise Contao and TYPO3. The remaining applications follow the
original order, with read/write variants last. JDrive and OpenFGA each use a fresh
restored instance shared with their corresponding read/write variant.

All modes use the post4 + Atlas binding and the accepted validation/key preparation
overlay (indexed validation, exact row reuse, keys enabled, shape disabled).
Only Base adds native_checkpoint.py from the native checkpoint sanity check.
The controller checks the service digest and counters before archiving every Base cell
and requires absence of a shortcut receipt in all other modes. Zero bypasses are legal.
The counters describe hooks and cannot be used to count SQLBlocks or SQLRegions.

From the repository root, inspect the current run with

```sh
Y=project-notes/measurements/visitweave-e2e-native-20261226
tail -1 "$Y/n26a-monitor.jsonl"
tail -4 "$Y/n26a.log"
```

The supervisor records the controller identity, samples every 30 seconds, waits for the
actual exit code and checks the final receipt. Each cell has its own two-second resource
watchdog, log and verified archive receipt under jobs/. A restart after a verified stop
uses the same frozen plan and a **fresh** alphanumeric tag with bash launch.sh from
this directory. Confirm there are no orphaned workers and verify database state first,
especially after a write. Do not repeat an image restore over an existing destination.
Previously accepted cells are verified and skipped by key. Failed attempts stay separate.

The primary result is the mean of three independent process means per workload and mode.
Each process has one cold workflow, two warmups and eight measured workflows. Each
workflow sums its HTTP operation durations. Pilot runs, warmups, cold runs and post-response
drain are excluded from the reported mean. See menu-results/ for the early two-app summary
and results/ for all 84 means, 252 process rows and operation records, under the measurement
directory. Only a passed supervisor stop receipt and complete.json establish completion.
