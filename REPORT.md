# Workspace statistics for Thread to Skills

EC602 Design by Software · Fall 2026 · Track 1

Yiyang Hong and Zhenyu Shi · Final report draft · December 2, 2026

## Problem and scope

Thread to Skills converts chat threads into reusable agent skills. The original `t2s stats` command reported workspace totals, status, and category counts. Issue #33 asked for views that show which chat sources and channels contribute skills and how ingest and distillation activity changes week by week. The project works from the pre-fix baseline `f016d9d6ef13f02321cfd2e6e25a19079cd8c946` in the team fork. The team branch's `311190a0785240fa1082f025399e6d9093d723b6` added the three flags, text and JSON output, and five tests. [Issue #33](https://github.com/fuleinist/thread-to-skill/issues/33) · [Team branch](https://github.com/haha-gongzi/thread-to-skill/tree/ec602-issue33)

The first local review added an ingest hint for empty workspaces and separated Slack `general` from Discord `general` in text and JSON. Workspaces with threads still show useful counts before any skills have been distilled. The user later supplied the submitted Proposal, which requires the timeline to count each successful thread ingestion and skill save. The follow-up corrected the earlier timeline's last-ingest calculation to match that requirement. The base JSON fields and flag-dependent extensions still describe the same output structures. The package installs from source with zero third-party runtime dependencies.

## Design decisions

### Channel identity and JSON representation

The store groups threads by `(source, channel)`. For each skill, it builds the set of groups referenced by the skill's indexed threads, then adds one to each group's skill count. One skill can contribute to several groups. Several threads in the same group still contribute one count for that skill. This models the attribution directly and means the sum of group skill counts can exceed the workspace total.

The initial team implementation used a JSON object keyed by channel name. With one Slack and one Discord thread named `general`, it returned a single row with two threads and two skills. The new array uses explicit `source`, `channel`, `threads`, and `skills` fields. This breaking change to the optional `by_channel` field requires existing consumers to read an array, but it allows both identities to be represented independently and avoids delimiter escaping. The array and table use the same stable order, descending by skills, then ascending by source and channel. Every channel group is included.

### Timeline based on recorded operations

The thread index stores one `ingested_at` per thread. That timestamp can show when an indexed thread was most recently imported, but a re-import overwrites it. An event log retains each successful operation and assigns it to the week it occurred. The submitted Proposal explicitly calls for the latter behavior, including re-ingestion and merges. The timeline uses the current and previous eleven local ISO weeks, including gaps. Base and breakdown counts continue to use the current index.

Each successful thread save now commits one `ingested` event with its index update in the existing SQLite database. A batch counts each successfully saved thread even if a later thread fails. The existing skill save path already records one `distilled` event for a new skill or merge. Dry runs and skipped or failed saves add no such event. The same thread can therefore contribute two events across two ingests while remaining one current thread. The timeline retains legacy `distilled` events. A last-ingest timestamp cannot tell how many earlier ingests occurred or when they happened, so the implementation adds no legacy ingest events and explains the history gap in text and documentation.

## Verification and reproduction

Testing ran on December 2, 2026, on an arm64 Mac with macOS 27.2.1 and project CPython 3.14.10. At the start of the Proposal pass, the 50-test suite passed. The cross-week regression then failed on the unmodified product code because the first week reported zero ingests. It passed after the fix, with one ingestion and one skill save in each week. New tests exercise same-week repetition, per-thread batch counting, partial failures, SQLite rollback, skill save exclusions, and legacy history. The final suite passed 56 tests, including 18 stats tests, and `compileall` passed. The demo showed 2 current threads and 2 skills, with 3 recorded ingestions and 3 skill saves. Both skills passed validation with zero errors. The Proposal review bundle preserves the local evidence. Remote CI was not run for this iteration.

From the archive's `thread-to-skill/` directory, run:

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q src
.venv/bin/python examples/demo_stats.py
```

The demo uses temporary storage, synthetic Slack and Discord exports, and the offline provider. See [DEMO.md](DEMO.md) for the presentation walkthrough and the explanation of the relevant tests and code.

## AI use and contribution record

Codex assisted with local setup, reproduction, implementation, tests, documentation, demo, and review packaging. In the first pass, an AI-written empty-text test ran `stats` before initializing the workspace and hit the missing-workspace guard. Codex added an offline `init` and captured the intended failure. The first pass also used the last-ingest timestamp while the submitted Proposal was unavailable. The user's later excerpt exposed that mismatch. Codex changed the cross-week expectation before editing product code, preserved the failing run, and implemented and verified event-based counting. [AI_LOG.md](AI_LOG.md)

| Contributor | Planned assignment in the submitted Proposal |
| --- | --- |
| Zhenyu Shi | Storage aggregation, timeline and event recording, and data-level tests. |
| Yiyang Hong | CLI options, table and JSON rendering, empty state, CLI tests, and documentation. |
| Both | Counting rules, mutual review, AI log, report, and the full project demo. |

These assignments describe the plan. The initial team commit `311190a` uses the Git handle `haha-gongzi`, and the AI-assisted local commits use the authorized Yiyang Hong repository identity. The actual individual contributions and whether the planned mutual review took place still require team confirmation.
