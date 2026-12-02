# EC602 Issue #33 demo

From the installed project directory, run the demo and focused tests.

```bash
.venv/bin/python examples/demo_stats.py
.venv/bin/python -m unittest discover -s tests -k stats -v
```

Follow the [README setup](README.md#ec602-track-1-reproduction) if the project still needs installation. The script uses the same interpreter to run the CLI and cleans up its temporary workspace. It imports the repository's synthetic Slack and Discord fixtures under the shared channel name `general`, then uses the offline provider to distill one skill per thread. It prints each CLI command as it runs.

## Five-minute walkthrough

| Time | Show and explain |
| --- | --- |
| 0:00–0:45 | Start the script. The first stats call suggests ingesting an export. After both ingests, both sources and both `general` channels show one thread and zero skills. |
| 0:45–1:30 | After distillation, each source has one skill. The channel table lists `discord / general` and `slack / general` separately. The tied rows appear in source and channel order. |
| 1:30–2:15 | Count 12 local ISO weeks, from oldest to newest. The current week usually shows two indexed threads and two successful distillations. Explain that a re-ingest updates the thread's timestamp, while every successful distillation records an event. |
| 2:15–3:00 | Show the combined JSON with its base fields, source mapping, ordered array of channel records, and week mapping. Each optional field appears when its flag is selected. The validator finishes with zero errors. |
| 3:00–4:00 | Run the focused tests. Point out the empty-text and same-name channel regressions, the skill deduplication case, and the fixed-clock ISO year and local Sunday cases. |
| 4:00–5:00 | Trace the data from `Store.stats_by_source()`, `Store.stats_by_channel()`, and `Store.stats_timeline()` in [store.py](src/thread_to_skill/store.py) to `cmd_stats()` in [cli.py](src/thread_to_skill/cli.py). The store counts each skill once per referenced group. The CLI controls the selected fields and prints the ingest guidance for an empty workspace. |

Each presenter should be able to explain why channel identity uses the source and channel together, why JSON includes both fields in each record, and what each timeline counter measures.
