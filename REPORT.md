# EC602 Final Project Report

Thread-to-Skill · EC602 Design by Software · Fall 2026 · Track 1

Yiyang Hong and Zhenyu Shi

## Problem and scope

Thread-to-Skill converts conversation threads into reusable agent skills. Issue #23 adds commands for sharing a skill and bringing a published skill into a local workspace. Issue #33 extends the workspace statistics command so users can see which sources and channels contribute skills and how ingest and distillation activity changes by week. The instructor agreed that we could continue work on Issue #33. The final course branch combines the two implementations in one CLI.

## Completed work

**Issue #23 — Skill publishing and importing.** The `t2s publish` command prepares a bundle with `SKILL.md`, `metadata.json`, and `README.md`. GitHub publication defaults to private. Public GitHub and ClawHub publication require an explicit `--public` flag. Source conversation references are excluded by default, and the publisher checks bundle files for detectable sensitive content. A dry run reports the proposed target, visibility, and files without making remote calls.

The `t2s import` command retrieves compatible bundles using the platform tooling. It checks the required files and metadata, validates the staged skill, and rejects a slug that already exists in the workspace. The importer saves a sanitized version of the metadata and registers the skill in the local SQLite store. An imported skill contributes to the workspace total. It has no indexed local thread references for source or channel attribution, and importing it adds no distillation event.

**Issue #33 — Workspace statistics.** The `t2s stats` command adds `--by-source`, `--by-channel`, and `--timeline`. The breakdowns show thread and skill counts. The timeline covers the current and previous eleven local ISO weeks, including weeks with zero recorded events. Text output includes an ingest hint for a new workspace, and JSON retains the base statistics and adds the selected breakdowns. Stored threads appear in the breakdowns before any skills have been distilled.

## Design decisions

### Channel identity and skill attribution

The initial implementation used channel names as JSON keys. That compact representation collapsed a Slack channel named `general` and a Discord channel with the same name into one entry. We chose to group threads by `(source, channel)` and return an array with explicit `source`, `channel`, `threads`, and `skills` fields. The array preserves both parts of the channel identity without requiring clients to split an encoded key.

For each skill, the store looks up the indexed threads it references and credits the skill once per distinct group. A skill distilled from three threads in Slack `general` contributes one skill to that channel. If it also references a thread in Discord `general`, it contributes one skill to that row as well. The sum across channel rows can exceed the workspace skill count.

### Timeline based on recorded operations

We could have grouped threads using the latest ingestion timestamp already stored on each thread record. That would reuse the current index, but a second ingestion would overwrite the first timestamp. The project proposal calls for counting repeated successful operations, so we use the existing SQLite event table. The thread index update and the `ingested` event commit together. A batch contributes one event per successfully saved thread, even when a later save in that batch fails. Distillation already records a `distilled` event after a successful new skill or merge save.

With this design, the current index can show one thread and one skill while the timeline shows two ingestions and two skill saves. Earlier workspaces retain their recorded distillation events. The latest timestamp on an older thread provides insufficient evidence to reconstruct how many times it was ingested or in which weeks.

## Verification and remaining work

The publish tests cover bundle preparation, visibility, reference handling, and simulated GitHub and ClawHub commands. The import tests exercise bundle validation, duplicate rejection, and local storage. The stats tests cover channel identity, repeated operations, partial failures, SQLite rollback, and ISO-week boundaries. The publish demo previews both targets and shows import help. The stats demo uses synthetic conversations to show attribution and the effect of repeat ingestion and merge on the timeline. Reproduction commands and current results accompany this report. [Demo walkthrough](DEMO.md) · [Finalization report](FINALIZATION_REPORT.md)

Live publishing and downloading through the application's GitHub and ClawHub integrations remain unverified. Local evidence comes from mocked remote commands and publish dry runs. The import format requires compatible metadata, and the automatic sensitive-content checks can miss private details. Merging into an imported skill also remains limited. The importer preserves the Markdown body and leaves the structured procedure and triggers used by the distillation merge path empty. A subsequent merge can replace the original steps with a generic fallback and lose the original triggers.

## Member contributions and AI assistance

**Zhenyu Shi** implemented publishing and importing for Issue #23, including the CLI commands, bundle handling, and associated tests. He also worked on source and channel statistics, CLI options, and tests for Issue #33. [Issue #23 contribution record](contributions/issue23/REPORT.md)

**Yiyang Hong** implemented the event-based timeline and empty-workspace handling for Issue #33. He worked on regression tests and documented the behavior of the statistics command. [Issue #33 contribution record](contributions/issue33/REPORT.md)

Both members used Codex to support project preparation and development. During review, comparison with the submitted proposal exposed an error in the early AI-assisted timeline. It counted a thread by its latest ingestion timestamp. A regression test ingested the same thread successfully in two separate weeks and found that the earlier week lost its count. We changed the timeline to count recorded ingestion events and reran the regression. The corrected version counted both operations while keeping a single current thread. [AI assistance log](AI_LOG.md)

## Demo video

Video link: pending — to be added before submission.
