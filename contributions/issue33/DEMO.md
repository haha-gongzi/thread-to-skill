# EC602 Issue #33 demo

From the installed project directory, run the demo and focused tests.

```bash
.venv/bin/python examples/demo_stats.py
.venv/bin/python -m unittest discover -s tests -k stats -v
```

The script runs the CLI with the project interpreter in a temporary workspace. It imports the synthetic Slack and Discord fixtures under the shared channel name `general`, uses the offline provider to distill one skill per thread, then repeats the Slack import and merges its existing skill. Each CLI command appears in the transcript. [Installation instructions](README.md#ec602-track-1-reproduction)

## Five-minute walkthrough

| Time | Show and explain |
| --- | --- |
| 0:00–0:45 | Start the script. The first stats call suggests ingesting an export. After both ingests, both sources and both `general` channels show one thread and zero skills. |
| 0:45–1:30 | Show the first two skill saves, then the Slack re-ingest and merge. The merge updates the original skill to version 2. The current workspace still has two threads and two skills, and the table keeps `discord / general` and `slack / general` separate. |
| 1:30–2:15 | Count 12 local ISO weeks, oldest first, including zero weeks. The demo records three ingestions and three successful skill saves. They usually fall in the same week and may span a local Monday boundary. Each saved thread counts once per successful import, including repeats, and every successful new skill or merge counts once. |
| 2:15–3:00 | Show the combined JSON with its base fields, source mapping, ordered array of channel records, and week mapping. Read the text timeline's explanation that earlier ingestions may be missing. The validator checks both skills with zero errors. |
| 3:00–4:00 | Run the focused tests. Show how they check separate operation counts across local weeks and preserve recorded skill saves when an older workspace has no ingestion events. |
| 4:00–5:00 | Trace an import from `Store.add_thread()`, which commits the index row and its event together, to `Store.stats_timeline()`. Then show how `cmd_stats()` renders the breakdowns chosen by flags. [Store code](src/thread_to_skill/store.py) · [CLI code](src/thread_to_skill/cli.py) |

Each presenter should be able to explain why channel identity uses both fields, how a successful repeated operation affects the timeline, and why a legacy week with zero recorded ingestions can still have had imports.
