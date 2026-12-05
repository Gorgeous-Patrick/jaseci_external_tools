# Wikipedia dynamic-access suite

`app/server.jac` is the exact existing Jac port from
`reproduction/ttg-continuation-benchmarks/wikipedia`. No business ability is
rewritten or simplified. Preparation appends only authenticated setup and full
state inspection walkers. The retained upstream Java procedure and source
hashes are in `provenance/`; this is a research adapter, not a BenchBase or
Wikipedia qualification claim.

The measured operation is the original `GetPageAnonymous`, with five reads:
Page, PageRestriction, IPBlock, Revision and Text. The final two predicates use
values loaded by earlier abilities. `visit [pages[0]]`, `visit [revisions[0]]`
and `visit [texts[0]]` remain unchanged.

The fixed `history64` fixture has 64 pages, four historical revisions per page,
775 nodes and 640 domain edges, plus 775 original-style Root attachments. Page,
revision and text integer ID domains are disjoint. The selected latest revision
is deliberately not the largest revision ID. Extra cross-page revision edges,
wrong-text candidates, same titles in different namespaces, and unrelated
restriction/IP rows make incorrect constant substitution or overbroad selection
observable. The measured target has one Page, two restrictions, one IP block,
one selected Revision and one selected Text; the full fixture is not the
claimed prefetch result.

`oracle/reference.py` independently follows fixture edges and predicates, then
checks the result against the original pinned SQLite relational oracle. Full
physical verification checks all fields, native identities, node/edge owners,
directions, multiplicity and every root attachment. The intentional extra
nonmatching edges are part of the expected state. Business reads must leave
that complete state unchanged.

The interface follows `deep_visit_suite`: `adapter(app, scale, seed)` exposes
`prepare_case`, `setup`, `operations`, `compare`, `reference` and `verify`.
The caller owns modes, configuration, authentication, runtime and database
lifecycle. Neither adapter nor oracle introduces sleeps, Future waits, runtime
policy overrides or query rewrites.

DB-free checks:

```sh
PYTHONPATH=jaseci_external_tools python3 -B -m unittest wiki_visit_suite.test_suite
```

These checks prove only source/fixture/oracle behavior. Actual SQLBlock count,
single ID-stage statement, publication/cache coverage, native correctness and
performance require the separately controlled native run.
