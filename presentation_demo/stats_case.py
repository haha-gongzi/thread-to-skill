"""Run the same synthetic CLI workflow against one EC602 code snapshot.

This presentation helper never edits the project and never publishes remotely.
Run it in a fresh Python process for each snapshot so imports cannot mix.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


FLAGS = ["--by-source", "--by-channel", "--timeline", "--json"]


def check(condition: bool, message: str) -> None:
    """Keep checks active even when Python is invoked with optimization."""
    if not condition:
        raise AssertionError(message)


def run_case(repo: Path, expect: str) -> dict:
    """Exercise genuine CLI operations in an isolated temporary workspace."""
    source = (repo / "src").resolve()
    check(source.is_dir(), f"Missing source directory: {source}")
    check("thread_to_skill" not in sys.modules, "Use a fresh Python process")
    sys.path.insert(0, str(source))

    import thread_to_skill
    from thread_to_skill.cli import main

    imported = Path(thread_to_skill.__file__).resolve()
    check(imported.is_relative_to(source), "Wrong code snapshot was imported")
    fixtures = repo / "tests" / "fixtures"

    with tempfile.TemporaryDirectory(prefix="ec602-stats-demo-") as temp:
        workspace = Path(temp) / "workspace"

        def cli(*args: str, expected: int = 0) -> tuple[str, str]:
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                try:
                    code = main(["--home", str(workspace), *args])
                except SystemExit as exc:
                    code = exc.code
            check(
                code == expected,
                f"Command {args!r}: expected exit {expected}, got {code}. "
                + stdout.getvalue() + stderr.getvalue(),
            )
            return stdout.getvalue(), stderr.getvalue()

        cli("init", "--provider", "offline")
        thread_ids = {}
        for export in (
            fixtures / "slack-export",
            fixtures / "discord" / "incidents.json",
        ):
            output, _ = cli("ingest", str(export), "--channel", "general", "--json")
            records = json.loads(output)
            check(len(records) == 1, f"Expected one thread from {export}")
            thread = records[0]
            thread_ids[thread["source"]] = thread["id"]
            cli("distill", thread["id"], "--provider", "offline")

        initial_output, _ = cli("stats", "--json")
        initial = json.loads(initial_output)
        check(initial["threads"] == 2 and initial["skills"] == 2,
              f"Unexpected initial totals: {initial}")

        # Re-import the same Slack thread and merge into its existing skill.
        cli("ingest", str(fixtures / "slack-export"), "--channel", "general")
        cli("distill", thread_ids["slack"], "--provider", "offline",
            "--on-duplicate", "merge")

        output, _ = cli("stats", "--json")
        totals = json.loads(output)
        check(totals["threads"] == 2 and totals["skills"] == 2,
              f"Repeat operations unexpectedly changed totals: {totals}")
        validation, _ = cli("validate", "--all")
        check("0 error(s)" in validation, validation)

        result = {
            "case": "issue33",
            "expected_snapshot": expect,
            "code_path": str(imported),
            "input": "Slack/general + Discord/general; repeat Slack ingestion and merge",
            "current_threads": totals["threads"],
            "current_skills": totals["skills"],
            "validation_errors": 0,
        }
        if expect == "before":
            _, error = cli("stats", *FLAGS, expected=2)
            check("unrecognized arguments" in error, error)
            check(all(flag in error for flag in FLAGS[:3]), error)
            result.update(
                extended_stats_exit=2,
                extended_stats_available=False,
                error=error.strip().splitlines()[-1],
            )
            return result

        output, _ = cli("stats", *FLAGS)
        stats = json.loads(output)
        check(stats["by_source"] == {
            "discord": {"threads": 1, "skills": 1},
            "slack": {"threads": 1, "skills": 1},
        }, f"Wrong source breakdown: {stats['by_source']}")
        check(stats["by_channel"] == [
            {"source": "discord", "channel": "general", "threads": 1, "skills": 1},
            {"source": "slack", "channel": "general", "threads": 1, "skills": 1},
        ], f"Wrong channel breakdown: {stats['by_channel']}")
        timeline = stats["timeline"]
        check(len(timeline) == 12, f"Expected twelve weeks: {timeline}")
        ingested = sum(row["ingested"] for row in timeline.values())
        distilled = sum(row["distilled"] for row in timeline.values())
        check((ingested, distilled) == (3, 3),
              f"Expected 3 ingestions and 3 saves, got {(ingested, distilled)}")
        result.update(
            extended_stats_exit=0,
            extended_stats_available=True,
            source_groups=stats["by_source"],
            channel_groups=stats["by_channel"],
            timeline_weeks=len(timeline),
            ingestion_events=ingested,
            skill_save_events=distilled,
        )
        return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--expect", required=True, choices=["before", "after"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = run_case(args.repo.resolve(), args.expect)
    except Exception as exc:
        print(f"DEMO FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"ISSUE #33 — {args.expect.upper()}")
        print("Input: Slack/general + Discord/general, then repeat Slack and merge")
        print("Current totals: 2 threads, 2 skills")
        if args.expect == "before":
            print(result["error"])
            print("Expected baseline limitation confirmed: extended statistics unavailable")
        else:
            print("Sources: discord=1 skill, slack=1 skill")
            print("Channels: discord/general=1 skill, slack/general=1 skill")
            print("Timeline: 12 weeks; 3 ingestion events, 3 successful skill saves")
            print("Validation: 2 skills, 0 errors")
            print("PASS: all expected counts and source/channel identities checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
