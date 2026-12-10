# EC602 Final Demo

The walkthrough uses the combined EC602 Track 1 branch. Follow the [README clone instructions](README.md#ec602-final-project-reproduction) or open the existing final checkout. Run these commands from its root in Bash or zsh on macOS.

```bash
export EC602_FINAL_REPO="$(pwd -P)"
uv sync
uv run python examples/demo_publish.py
uv run python examples/demo_stats.py
uv run python -m unittest discover -s tests -v
bash presentation_demo/run_demo.sh check --after "$EC602_FINAL_REPO"
```

Both example scripts use synthetic fixtures and temporary workspaces.

1. **Issue #23.** The publishing example generates a local skill and previews GitHub's default private visibility, explicit public visibility, and a ClawHub bundle. It also shows import help. The rehearsal additionally runs a mocked GitHub download and checks local bundle validation, registration, and duplicate rejection.
2. **Issue #33.** The statistics example shows text and JSON output. Slack and Discord each have a `general` row. The example finishes with two current threads and two skills, plus three recorded ingestions and three recorded skill saves after a repeat ingestion and a merge. Both resulting skills pass validation.
3. **Before and after.** The rehearsal checks the snapshot file hashes and runs the same feature assertions against the original and final versions. It also compares the early and final implementations with the cross-week re-ingestion regression. Missing functionality and the early timeline bug cause expected failures in the historical versions. The overall run should end with `REHEARSAL CHECK PASSED`.

The application demonstrations cover dry-run publication and mocked remote operations. Live skill publishing and downloading through GitHub and ClawHub remain unverified. [Rehearsal cases](presentation_demo/README.md) · [Verification results](FINALIZATION_REPORT.md)
