# Workspace statistics for Thread to Skills

EC602 Design by Software · Fall 2026 · Track 1

Yiyang Hong and Zhenyu Shi · Final report · December 3, 2026

## Problem and scope

Thread to Skills converts chat threads into reusable agent skills. The original `t2s stats` command reported workspace totals, status, and category counts. Issue #33 asked for views that show which chat sources and channels contribute skills and how ingest and distillation activity changes week by week. We started from `f016d9d6ef13f02321cfd2e6e25a19079cd8c946` in the team fork. The public `ec602-issue33` branch contains the initial implementation at `311190a`. The finished project is available in the final review archive and on the local `ec602-stats-complete` branch. [Issue #33](https://github.com/fuleinist/thread-to-skill/issues/33) · [Team fork](https://github.com/haha-gongzi/thread-to-skill) · [Initial team branch](https://github.com/haha-gongzi/thread-to-skill/tree/ec602-issue33)

We completed the proposed source and channel views and a twelve-week timeline of successful ingestions and skill saves. Each view is available in text and JSON. The command separates Slack `general` from Discord `general`, provides an ingest hint for empty workspaces, and shows meaningful counts before any skills have been saved. The base JSON fields remain available, with breakdown fields added only when their flags are selected. The package installs from source with zero third-party runtime dependencies.

## Design decisions

### Channel identity and JSON representation

The store groups threads by `(source, channel)`. For each skill, it builds the set of groups referenced by the skill's indexed threads, then adds one to each group's skill count. One skill can contribute to several groups. Several threads in the same group still contribute one count for that skill. This models the attribution directly and means the sum of group skill counts can exceed the workspace total.

The initial implementation keyed the JSON by channel name, so Slack `general` and Discord `general` collapsed into a single entry. The final `by_channel` field is an array with explicit `source`, `channel`, `threads`, and `skills` fields. Consumers of the initial version need to read an array, which represents both identity fields independently and avoids delimiter escaping. The array and table include every channel group, ordered by descending skill count, then ascending source and channel.

### Timeline based on recorded operations

The thread index stores one `ingested_at` per thread. A re-import overwrites that timestamp. An event log retains each successful operation and assigns it to the week it occurred, fulfilling the Proposal's requirement to count re-ingestions and merges. The timeline covers the current and previous eleven local ISO weeks, with zeros for weeks without recorded events. Base and breakdown counts describe the current index.

Each successful thread save now commits one `ingested` event with its index update in the existing SQLite database. A batch counts each successfully saved thread even if a later thread fails. The existing skill save path already records one `distilled` event for a new skill or merge. Dry runs and skipped or failed saves add no such event. The same thread can therefore contribute two events across two ingests while remaining one current thread. The timeline retains legacy `distilled` events. A last-ingest timestamp cannot tell how many earlier ingests occurred or when they happened, so the implementation adds no legacy ingest events and explains the history gap in text and documentation.

## Verification and reproduction

On December 2, 2026, we verified implementation `3f98a2a9d8a5cba12c4f552d8b8db1d479c8e95c` locally on an arm64 Mac running macOS 27.2.1 and CPython 3.14.10. The complete suite passed 56 tests, including 18 stats tests. These cover per-thread batch counting, partial failures, SQLite rollback, ISO week boundaries, and legacy history. `compileall` passed. The offline demo showed 2 current threads and 2 skills, with 3 recorded ingestions and 3 skill saves. Both skills passed validation with zero errors. The December 3 documentation pass checked that the implementation and tests match the verified revision and carried forward those results. Verification was local.

The final archive includes the `thread-to-skill/` directory. Run the following commands there to reproduce the results.

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q src
.venv/bin/python examples/demo_stats.py
```

The demo uses temporary storage, synthetic Slack and Discord exports, and the offline provider. [Demo walkthrough](DEMO.md)

## Member contributions

Zhenyu Shi implemented source and channel statistics and developed the associated CLI options and tests.

Yiyang Hong implemented event-based timeline counting, improved empty-workspace handling, and updated regression tests and documentation.

## AI assistance

Both members used Codex to support project preparation and code development. Verification included comparison with the submitted Proposal, targeted regression tests, the full unittest suite, and an offline demonstration. An early AI-assisted version counted only each thread’s latest ingestion. Once the submitted Proposal became available during review, this was identified as inconsistent with its requirement to count repeated successful ingestions. A regression test reproduced the mismatch before the implementation was corrected to use ingestion events. The regression and full suite then passed. [AI assistance log](../../AI_LOG.md)
