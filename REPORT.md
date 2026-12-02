# Workspace statistics for Thread to Skills

EC602 Design by Software · Fall 2026 · Track 1

Yiyang Hong and Zhenyu Shi · Final report draft · December 2, 2026

## Problem and scope

Thread to Skills converts chat threads into reusable agent skills. The original `t2s stats` command reported workspace totals, status, and category counts. Issue #33 asked for views that show which chat sources and channels contribute skills and how ingest and distillation activity changes week by week. The project works from the pre-fix baseline `f016d9d6ef13f02321cfd2e6e25a19079cd8c946` in the team fork. The team branch's `311190a0785240fa1082f025399e6d9093d723b6` added the three flags, text and JSON output, and five tests. [Issue #33](https://github.com/fuleinist/thread-to-skill/issues/33) · [Team branch](https://github.com/haha-gongzi/thread-to-skill/tree/ec602-issue33)

This iteration completed two behaviors found during review. An initialized empty workspace now prints a short ingest hint in text mode, while a workspace with threads still shows useful counts before any skills have been distilled. Channel statistics now separate Slack `general` and Discord `general` and show both identifiers in text and JSON. The CLI preserves the base JSON fields and adds optional fields only for selected flags. The changes include synthetic regression and boundary tests, an offline demo, updated reference docs, and a review bundle. The application still installs from source with no third-party runtime dependencies.

## Design decisions

### Channel identity and JSON representation

The store groups threads by `(source, channel)`. For each skill, it builds the set of groups referenced by the skill's indexed threads, then adds one to each group's skill count. One skill can contribute to several groups. Several threads in the same group still contribute one count for that skill. This models the attribution directly and means the sum of group skill counts can exceed the workspace total.

The initial team implementation used a JSON object keyed by channel name. With one Slack and one Discord thread named `general`, it returned a single row with two threads and two skills. The new array uses explicit `source`, `channel`, `threads`, and `skills` fields. This breaking change to the optional `by_channel` field requires existing consumers to read an array, but it allows both identities to be represented independently and avoids delimiter escaping. The array and table use the same stable order, descending by skills, then ascending by source and channel. Every channel group is included.

### Timeline based on the existing index and event log

The twelve buckets cover the current local ISO week and the preceding eleven, including gaps. Week labels use the ISO week-year, so January dates can appear under the previous year. Timestamps are interpreted in local time for their week assignment. Each existing thread contributes one `ingested` count using its latest `ingested_at`. Every successful `distilled` event contributes one `distilled` count. The test that imports and distills the same thread twice observes one indexed ingest and two successful distillations, even when both distillations update one skill.

Keeping this contract makes the view usable with existing workspaces and requires no data migration. The thread index overwrites the prior ingest timestamp on re-import, so the timeline cannot recover every historical ingest. The issue describes weekly ingests and distillations without defining repeat counting. The course Proposal was not found in the accessible project records. The team still needs to confirm that the submitted Proposal agrees with these counters.

## Verification and reproduction

Testing ran on December 2, 2026, on an arm64 Mac with macOS 27.2.1 and project CPython 3.14.10. The original revision passed 38 tests in an isolated environment. The pre-change team revision passed 43 tests. Two targeted regressions then failed on the unmodified product code for the expected reasons. The same two passed after the fixes. The final suite passed 50 tests, and the 12 tests selected by `-k stats` passed. The compilation check passed. The offline demo showed distinct channel rows and twelve weeks, and validation reported zero errors for two generated skills. The evidence is in the review bundle. These results reflect local execution. Remote CI was not run for this iteration.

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

Codex assisted with local setup, reproduction, implementation, tests, documentation, demo, and review packaging. One observed AI error was the initial empty-text test setup. It ran `stats` before initializing the workspace, so it hit the CLI's missing-workspace error. Codex added an offline `init` step and reran both tests on the original product code to capture the intended failures. The first attempt and the corrected run are recorded separately. [AI_LOG.md](AI_LOG.md)

| Contributor | Evidence and remaining confirmation |
| --- | --- |
| Yiyang Hong | Team member. The local follow-up commit uses the authorized repository identity for Yiyang Hong, with AI-assisted work described above. Confirm personally authored code or documents, review, and presentation contributions before submission. |
| Zhenyu Shi | Team member. Confirm personally authored code or documents, review, and presentation contributions before submission. |

Commit `311190a` documents the team's initial implementation and uses the Git handle `haha-gongzi`. The visible history does not substantiate an individual split of that work. Add the confirmed contribution split and any human review details, and compare the timeline definition with the submitted Proposal before finalizing the course report.
