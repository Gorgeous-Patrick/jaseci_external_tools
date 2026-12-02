# Inventory correction v2 — source/metadata only

V1 source/metadata remains preserved. Use `prepare_inputs_v2.py` and
`render_report_v2.py` for the current inventory; the Deck primitives are unchanged.

The initial copied `sf0001` fixture is **invalid_fixture**: 800 PartSupp rows have
only 700 unique `(ps_partkey, ps_suppkey)` keys. Full PK/FK receipt:
`project-notes/measurements/ttg-deep-tpch-20261202/fixture-integrity-v1.json`.
Rows and old artifacts are not deduplicated or replaced. All 22 query × 3 variant
cells (66) stay in the report with `invalid_fixture`, n=0 and null timing/count
metrics. They are not relabelled query failures, successful empties or timeouts.

`sf001` passes the same fixture PK/FK checks; all 22 queries × 3 variants remain
planned, not presumed native accepted. Deep ten × two proposed sizes × three
variants remain planned. The pending inventory therefore contains all 192
intended cells, 66 terminal invalid-fixture and 126 unresolved/planned cells;
every measured metric remains null. Planned n is null, never a fabricated zero.

Watershed moderate has an actual **Off smoke**, not a primary timing sample:
three business operations, each exact FIFO/depth result, 119 traversed nodes,
maximum domain depth7; full state/root/direction/owner and application restart
checks pass. The recorded summary is
`project-notes/measurements/ttg-deep-remote-20261202/smoke-deep-v1/summary.json`.
Only that scale's native depth metadata is populated; other native depths remain
unset. Stored expected depth metadata is not silently promoted to actual proof.

Renderer status enum now explicitly includes `invalid_fixture`. Final accepted
input must retain all66 initial sf0001 cells with null measurements, independently
of any later separately versioned fixture. No rendering is performed here.
