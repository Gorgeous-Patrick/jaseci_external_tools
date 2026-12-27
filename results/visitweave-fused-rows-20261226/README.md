# VisitWeave fused rows · provisional checkpoint

**Formal performance unverified.** 此提交仅保存候选实现与短测，尚未通过完整正式实验确认性能。请勿用短测替换正式结果。

The [candidate](reproduction/visitweave-fused-rows-20261226/inline_rows.py) installs after the [Dec 26 control](../visitweave-full-20261226/README.md) with the frozen Jac revision dd5985001e852ffa4cb39d0e43b1916ba4f5be2f, post4, Atlas fixes and native single-read shortcut. It projects target fields from the existing join and reuses decoded properties in validation. The short tests exercised both changes together. The [cancelled round](ABANDONED-a26.json) used the earlier control. Its partial observations cannot establish performance for this candidate.

* [Seven-workload ranking report](project-notes/measurements/visitweave-rank-20261226/REPORT-zh.md) covers 44 processes. Each ran one cold, two warmup and eight evaluation workflows. Of 28 workload/mode combinations, 16 have separate control and candidate processes. The other 12 share one measurement. Execution order and single-process noise limit interpretation. Client protocol and HTTP times came from the same short runs.
* [Initial four-workload comparison](project-notes/measurements/visitweave-fused-rows-20261226/REPORT-zh.md) includes the JDrive negative control. The expanded study reuses 19 processes from the initial study. Do not pool the two reports as independent samples.
* [Correctness and limits](project-notes/measurements/visitweave-fused-rows-20261226/SEMANTICS-zh.md) and [capture notes](reproduction/visitweave-fused-rows-20261226/README.md) describe the exact scope.

Run `python3 -B verify.py` here with Python 3.12. It checks file digests, runs four portable tests, recomputes the seven-workload means and ranks from request summaries, and checks the rendered tables. Request times are milliseconds. The fifth projection test imports the lab plan reader lazily in this copy so the four portable tests work offline. The candidate itself is byte-identical to the tested file.

Capture scripts are historical lab sources. Live capture and validation against the raw wire stream require the original sealed plans, private archives, driver and restored databases. Receipt paths and hashes refer to those private inputs. This checkpoint excludes connection credentials, raw SQL arguments and restore images.
