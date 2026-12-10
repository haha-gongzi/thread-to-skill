# EC602 before-and-after demonstration

Run from the root of the combined EC602 checkout in Bash or zsh on macOS:

```bash
export EC602_FINAL_REPO="$(pwd -P)"
bash presentation_demo/run_demo.sh check --after "$EC602_FINAL_REPO"
```

The runner uses an existing Python 3.10 or newer. If you ran `uv sync`, it prefers the final checkout’s `.venv`. You can select a specific interpreter with `EC602_DEMO_PYTHON`.

The rehearsal checks all snapshot checksums, compares feature availability, runs the same acceptance tests against the historical and current implementations, displays excerpts from the final production code, and runs the current project test suite. A successful run ends with `REHEARSAL CHECK PASSED`. Logs are written to `presentation_demo/results/`.

## Run individual cases

```bash
bash presentation_demo/run_demo.sh before
bash presentation_demo/run_demo.sh after --after "$EC602_FINAL_REPO"
bash presentation_demo/run_demo.sh regression --after "$EC602_FINAL_REPO"
bash presentation_demo/run_demo.sh timeline --after "$EC602_FINAL_REPO"
bash presentation_demo/run_demo.sh code --section publish --after "$EC602_FINAL_REPO"
bash presentation_demo/run_demo.sh code --section stats --after "$EC602_FINAL_REPO"
bash presentation_demo/run_demo.sh tests --after "$EC602_FINAL_REPO"
```

| Case | What to verify |
| --- | --- |
| `before` | The original snapshot, `f016d9d`, rejects `publish` and `import` and lacks the expanded `stats` flags. |
| `after` | Issue #23 previews a private package containing `README.md`, `SKILL.md`, and `metadata.json`. Import uses a mocked GitHub download with real local validation and registration. Issue #33 reports separate Slack and Discord `general` channels, two current threads and skills, and three ingestion events and skill saves. |
| `regression` | The same two acceptance tests fail for missing functionality in the original snapshot and pass in the final checkout. These tests run separately from the project suite. |
| `timeline` | In the intermediate snapshot, `3a2f0c4`, re-ingesting one thread in a later week hides the earlier ingestion. The final checkout reports one unique thread and one event in each week. The same history acceptance test fails in the intermediate snapshot and passes in the final checkout. |
| `code` | Prints production source excerpts with line numbers for publish privacy, dry-run behavior, and transactional timeline logging. |
| `tests` | Runs `unittest discover -s tests -v` against the final checkout and reports the observed count. |

The inputs are synthetic. The publish preview and import demonstration do not contact GitHub or ClawHub. The known loss of original steps or triggers when subsequently merging an imported skill remains outside the verified demonstration.

## Snapshot provenance

[`SOURCE_MANIFEST.json`](SOURCE_MANIFEST.json) records the historical revision references, the source archive SHA-256, and the 120 snapshot file checksums. Git attributes preserve the snapshot bytes across platforms. The archive snapshot can also be replayed by passing `--after "$EC602_FINAL_REPO/presentation_demo/snapshots/combined"`. Use the final checkout as `--after` when reproducing the submitted revision.
