# Complete benchmark figures (Dec 7)

`render.py` produces separate compact HTTP and Access/group-count figures,
along with process/workflow CSVs. This is report code, not a new measurement
arm. It imports neither Jac nor a database client.

The input selection manifest must contain:

- `performance_exports`: named `{path, sha256}` references to stopped,
  validated performance analysis JSON (`processes` schema from the Dec 6
  `summarize_performance.py`).
- `acceptance_and_reuse_receipt`: the checked receipt that establishes
  canonical cells, source/config/fixture/input equivalence, and exclusions.
  The renderer verifies the file hash; the experiment coordinator verifies
  its substantive claims before supplying it.
- `expected_repeat_ids`, normally `[0, 1, 2]`, and
  `evaluation_workflows_per_process`, normally `3`.
- `cases`: ordered objects with `case_id`, `source_case`, `export`, `label`,
  and `category` (`suitable` or `candidate`). Every selected case must have all
  three modes and all declared process repeats. Other scales in a source
  export are not silently included.
- Optional `count_export`: a checked JSON with `rows`, each a complete
  diagnostic workflow with the fields exported by
  `../ttg-complete-counts-20261207/analyze.py`. Select one same-input workflow
  explicitly per case; do not silently average different operations or modes.

HTTP estimand: sum the HTTP times of all operations in each workflow; mean
the declared evaluation workflows within each process, then take the equally
weighted arithmetic mean of the process means. Dots are descriptive process
means relative to the Off mean, not confidence intervals. CSVs retain cold,
warmup, evaluation, all process vectors, paired repeat ratios and regressions.
This does not estimate model CPU overhead or a causal decomposition.

Counts are logical native Accesses, strict intra groups, and dynamic
interprocedural bound groups with validated native demand membership.
Static template counts are supplementary. Unknown counts remain unknown;
uncovered reads and evidence methods must accompany the figure. An inferred
source/oracle baseline must not be relabelled as a runtime measurement.

The 14 suitable workloads and 3 additional conditional candidates are shown
without discarding slow cases. Only larger Deep workloads enter this matrix;
Wikipedia and the conditional linked-list diagnostic remain outside it.
The database host is clarity1 and the Jac runtime host is local.

No paper repository is edited by this code. Select a fresh output directory
in the experiment workspace (or bounded RAM staging); package validated
results in `jaseci_external_tools` after completion.
