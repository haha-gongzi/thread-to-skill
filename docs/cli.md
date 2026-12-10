# CLI reference

```text
t2s [--home PATH] <command> [options]
```

`--home` selects the workspace. Without it, the CLI looks for `.thread2skill` in the current directory and its parents, then `T2S_HOME`, then `./.thread2skill`.

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Error (bad input, provider failure, validation error) |
| `2` | No-op: duplicate skipped, or manual prompt written |
| `130` | Interrupted |

---

## `t2s init`

Create a workspace.

```bash
t2s init
t2s init --provider offline
t2s init --no-redact
t2s init --force
```

| Option | Default | Meaning |
|---|---|---|
| `--provider` | `auto` | `auto`, `offline`, `openai`, `anthropic`, `ollama`, `command`, `manual` |
| `--no-redact` | off | Disable built-in redaction (synthetic/public data only) |
| `--force` | off | Update an existing workspace without deleting skills or threads |

Creates `config.json`, `index.db`, `skills/`, `threads/`, and `prompts/`.

---

## `t2s ingest`

Load exports into the local index.

```bash
t2s ingest ./slack-export
t2s ingest ./discord.json ./whatsapp.txt
t2s ingest ./export.zip --format auto
t2s ingest ./messages.jsonl --gap-minutes 30
t2s ingest ./slack-export --json
```

| Option | Default | Meaning |
|---|---|---|
| `--format` | `auto` | `auto`, `slack`, `discord`, `whatsapp`, `telegram`, `jsonl`, `json`, `markdown`, `text` |
| `--gap-minutes` | `60` | Split unthreaded messages on this quiet gap |
| `--channel` | from export | Override the channel name |
| `--title` | first line | Override the thread title |
| `--json` | off | Machine-readable output |

Each accepted thread is written to `threads/<id>.json` after redaction. SQLite then commits the thread upsert and one `ingested` event together. The counting unit is one successful thread save, including a re-import of the same thread. If a later thread in the command fails, earlier successful thread saves and their events remain.

---

## `t2s distill`

Turn one or more threads into a skill.

```bash
t2s distill latest
t2s distill f14de44f6ca5
t2s distill latest --provider offline
t2s distill latest --provider openai --model gpt-4o-mini
t2s distill latest --on-duplicate merge
t2s distill latest --install claude,agents
t2s distill latest --dry-run --json
```

| Option | Default | Meaning |
|---|---|---|
| `threads` | required | Thread IDs, unique prefixes, or `latest` |
| `--provider` | workspace default | Overrides `config.json` |
| `--model` | provider default | Model name |
| `--base-url` | provider default | OpenAI-compatible or Anthropic base URL |
| `--api-key-env` | provider default | Read the key from this environment variable |
| `--command` | — | Command provider; receives the prompt on stdin |
| `--timeout` | `120` | Provider timeout in seconds |
| `--category` | inferred | Force a taxonomy category |
| `--tags` | — | Comma-separated extra tags |
| `--slug` | generated | Explicit slug |
| `--on-duplicate` | `warn` | `warn`, `skip`, `merge`, `new` |
| `--install` | — | Comma-separated harnesses or `all` |
| `--scope` | `user` | `user` or `project` |
| `--project-root` | cwd | Project root for `project` scope |
| `--force` | off | Overwrite an existing unmanaged install |
| `--dry-run` | off | Print the normalized data without saving |
| `--json` | off | Machine-readable output |

Provider notes:

- `auto` uses `OPENAI_API_KEY`, then `ANTHROPIC_API_KEY`, then `offline`.
- `openai` also reads `OPENAI_BASE_URL`.
- `anthropic` also reads `ANTHROPIC_BASE_URL`.
- `ollama` reads `OLLAMA_HOST`.
- `command` reads the full prompt on stdin and must write a JSON object to stdout.
- `manual` writes a prompt to `prompts/` and exits 2.

---

## `t2s list`

```bash
t2s list
t2s list --category engineering/testing
t2s list --tag retry
t2s list --status active
t2s list --json
```

Columns: slug, category, confidence, version, status, uses, title.

---

## `t2s show`

```bash
t2s show checkout-integration-tests-fail
t2s show checkout-integration-tests-fail --raw
t2s show checkout-integration-tests-fail --json
```

`--raw` prints the full `SKILL.md`.

---

## `t2s search`

```bash
t2s search "flaky integration tests"
t2s search postgres --limit 5 --json
```

Uses FTS5 when available, otherwise `LIKE`.

---

## `t2s suggest`

Rank skills for a prompt. This is the command hooks call.

```bash
t2s suggest "integration tests are flaky with postgres"
t2s suggest "release checklist" --threshold 0.1 --limit 5
t2s suggest "on-call handover" --format json
```

| Option | Default | Meaning |
|---|---|---|
| `prompt` | stdin if empty | Prompt text |
| `--format` | `text` | `text`, `json`, `claude`, `cursor`, `deepseek` |
| `--threshold` | `0.18` | Minimum score |
| `--limit` | `3` | Maximum suggestions |
| `--category` | — | Restrict to a category |

No match means no output (exit 0), which keeps hooks quiet.

---

## `t2s feedback`

```bash
t2s feedback <slug> --outcome worked
t2s feedback <slug> --outcome failed --note "migration still drifted"
t2s feedback <slug> --outcome accepted
```

Outcomes: `worked`, `failed`, `accepted`, `suggested`.

Updates confidence, counters, `last_used_at`, and `needs-review` status. Records an event.

---

## `t2s install`

```bash
t2s install <slug> --harness claude
t2s install <slug> --harness all
t2s install <slug> --harness claude,agents --scope project --project-root .
t2s install <slug> --harness cursor --force
```

| Option | Default | Meaning |
|---|---|---|
| `--harness` | `agents` | Comma-separated harnesses or `all` |
| `--scope` | `user` | `user` or `project` |
| `--project-root` | cwd | Project root for `project` scope |
| `--force` | off | Replace an existing unmanaged directory |
| `--json` | off | Machine-readable output |

Harnesses: `agents`, `claude`, `cursor`, `openclaw`, `hermes`, `deepseek`, `codex`, `copilot`.

---

## `t2s hooks install`

```bash
t2s hooks install --harness all
t2s hooks install --harness claude --scope project
t2s hooks install --harness cursor --scope project --dry-run
t2s hooks install --harness hermes
t2s hooks install --harness openclaw
```

| Option | Default | Meaning |
|---|---|---|
| `--harness` | `all` | Comma-separated: `claude`, `cursor`, `deepseek`, `hermes`, `openclaw` |
| `--scope` | `user` | `user` or `project` |
| `--project-root` | cwd | Project root for `project` scope |
| `--dry-run` | off | Report paths without writing |
| `--json` | off | Machine-readable output |

Existing settings are backed up before writing. Managed entries are idempotent.

---

## `t2s validate`

```bash
t2s validate <slug>
t2s validate --all
```

Checks the Agent Skills layout, frontmatter, metadata, references, and likely secrets. Errors exit 1; warnings do not.

---

## `t2s stats`

```bash
t2s stats
t2s stats --json
t2s stats --by-source
t2s stats --by-channel
t2s stats --timeline
t2s stats --by-source --by-channel --timeline --json
```

The text view shows totals, skill status and category counts when available, and recent events. An initialized workspace with zero threads and zero skills shows `t2s ingest <path>` guidance. A workspace with threads and zero skills still shows its thread total and any requested breakdowns.

- `--by-source` groups indexed threads by source, such as `slack` or `discord`.
- `--by-channel` groups indexed threads by the pair `(source, channel)`. The table has both columns. It includes every group, ordered by descending skill count, then ascending source and channel name for ties.
- `--timeline` displays the current local ISO week and the previous 11, from oldest to newest. Each week starts on local Monday and uses its ISO week-year. Weeks with no recorded events have zero counts.
- `--json` returns a single JSON object. The base fields are `threads`, `skills`, `by_status`, and `by_category`. Select any combination of breakdown flags to add the corresponding `by_source`, `by_channel`, and `timeline` fields. `by_source` maps source names to counts, while `timeline` maps `YYYY-Www` keys to counters.

A skill contributes once to each source or channel group represented by its indexed thread references. Multiple references in a group count once, and a skill linked across groups contributes to each of them. As a result, adding group skill counts can exceed the workspace skill total. References to absent threads contribute no group counts.

`ingested` counts one recorded event per successfully saved thread, including repeated imports of the same thread. `distilled` counts one event per successful skill save, including new skills and merges. Dry runs, skipped duplicates, and failed saves add no successful skill save events. Workspace totals and the source and channel views still describe the current index. One thread imported twice and distilled twice, with the second save merged into the first skill, contributes one current thread, one current skill, two ingestions, and two skill saves.

Timeline ingestion history starts with actual `ingested` events recorded by this version. Older workspaces retain their recorded `distilled` events. Older ingestions were stored only as the latest timestamp for each indexed thread, so the timeline does not reconstruct those operations. A zero ingestion count means the week has no recorded ingestion events. Earlier imports may still have occurred. The text timeline includes this history note. The JSON timeline maintains its numeric `ingested` and `distilled` fields.

In a fresh initialized workspace, requested JSON extensions are `{}` for `by_source`, `[]` for `by_channel`, and all twelve zero-filled weeks for `timeline`. The text guidance appears only in text mode.

For example, `t2s stats --by-channel --json` can return:

```json
{
  "threads": 2,
  "skills": 2,
  "by_status": {"active": 2},
  "by_category": {"engineering/testing": 1, "operations/incidents": 1},
  "by_channel": [
    {"source": "discord", "channel": "general", "threads": 1, "skills": 1},
    {"source": "slack", "channel": "general", "threads": 1, "skills": 1}
  ]
}
```

The initial team version keyed `by_channel` by name, so it represented these two `general` channels as a single entry. The array carries both identity fields independently and preserves the same row order as the table. Consumers of the earlier structure should read the records and use both fields as the group identity.

---

## `t2s doctor`

```bash
t2s doctor
t2s doctor --json
```

Checks Python version, workspace, SQLite file, `t2s` on `PATH`, and provider environment variables.

---

## `t2s version`

```bash
t2s version
t2s --version
```

## publish

Publish a local skill bundle to GitHub or ClawHub.

```bash
t2s publish SLUG [OPTIONS]
```

| Argument | Description |
| --- | --- |
| SLUG | Local skill slug |
| --target | github or clawhub; default: github |
| --private | Request private publication |
| --public | Explicitly allow public publication |
| --org | GitHub organization |
| --repo | Custom GitHub repository name |
| --include-references | Include source conversation references |
| --dry-run | Preview without network operations |
| --json | Return structured JSON output |

The default GitHub repository name is `skills-SLUG`.

The default bundle contains:

- SKILL.md
- metadata.json
- README.md

Source references are excluded unless explicitly requested.
Detected sensitive information causes publication to fail.

ClawHub requires `--public`.

## import

Import a compatible published skill into the local workspace.

```bash
t2s import SOURCE [OPTIONS]
```

| Argument | Description |
| --- | --- |
| SOURCE | GitHub owner/repository, GitHub URL, or ClawHub slug |
| --target | github or clawhub; default: github |
| --json | Return structured JSON output |

The importer validates bundle files, rejects duplicate skills,
checks detectable sensitive information, sanitizes metadata,
and registers the skill in the local SQLite index.

Source conversation reference files are not imported.

GitHub and ClawHub subprocess operations use a 120-second
timeout per command.

### Examples

```bash
t2s publish my-skill --dry-run --json
t2s publish my-skill --target github
t2s publish my-skill --target clawhub --public

t2s import owner/repository --target github
t2s import my-skill --target clawhub

t2s list
t2s validate --all
```

### Limitations

- Remote operations require the corresponding external CLI.
- Live platform compatibility has not been verified.
- Import requires a compatible bundle with SKILL.md
  and metadata.json.
- Existing GitHub repositories are not updated automatically.
- Sensitive information detection is not exhaustive.
