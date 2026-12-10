#!/usr/bin/env python3
"""Run reproducible EC602 presentation cases against historical snapshots and the final checkout.

No package installation, network access, credentials, or live publication is
required. Each snapshot runs in a fresh Python process and temporary workspace.
The historical source snapshots are unmodified; helpers are presentation tools.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parent


def capture(
    arguments: list[str], repo: Path | None = None, expected_exit: int = 0,
) -> str:
    """Capture real child output and fail if a checked behavior changes."""
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment.pop("PYTHONPATH", None)
    if repo is not None:
        environment["PYTHONPATH"] = str(repo / "src")
    result = subprocess.run(
        [sys.executable, *arguments],
        cwd=repo if repo is not None else ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    output = result.stdout + result.stderr
    if result.returncode != expected_exit:
        raise RuntimeError(
            f"Child exited {result.returncode}: {' '.join(arguments)}\n{output}"
        )
    return output


def verify_snapshots() -> int:
    """Detect accidental edits to the supplied presentation snapshots."""
    manifest = json.loads((ROOT / "SOURCE_MANIFEST.json").read_text())
    entries = manifest["files"]
    for relative, expected in entries.items():
        file = ROOT / relative
        actual = hashlib.sha256(file.read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"Snapshot checksum mismatch: {relative}")
    return len(entries)


def case_before() -> str:
    repo = ROOT / "snapshots" / "original"
    lines = ["BEFORE — original baseline f016d9d (feature availability)"]
    lines.append(capture([
        str(ROOT / "publish_case.py"), "--repo", str(repo), "--case", "before",
    ]).strip())
    lines.append(capture([
        str(ROOT / "stats_case.py"), "--repo", str(repo), "--expect", "before",
    ]).strip())
    return "\n\n".join(lines) + "\n"


def case_after(repo: Path) -> str:
    lines = ["AFTER — combined implementation (offline acceptance cases)"]
    lines.append(capture([
        str(ROOT / "publish_case.py"), "--repo", str(repo), "--case", "after",
    ]).strip())
    lines.append(capture([
        str(ROOT / "stats_case.py"), "--repo", str(repo), "--expect", "after",
    ]).strip())
    return "\n\n".join(lines) + "\n"


def case_timeline(repo: Path) -> str:
    """Compare an actual historical bug, separately from absent features."""
    old = ROOT / "snapshots" / "intermediate"
    results = []
    for snapshot, expected in ((old, "before"), (repo, "after")):
        raw = capture([
            str(ROOT / "timeline_case.py"), "--repo", str(snapshot),
            "--expect", expected, "--json",
        ])
        results.append(json.loads(raw))
    before, after = results
    old_counts = before["observed_ingestion_counts"]
    new_counts = after["observed_ingestion_counts"]
    regression = ROOT / "test_history_acceptance.py"
    old_test = capture([str(regression), "--repo", str(old)], expected_exit=1)
    new_test = capture([str(regression), "--repo", str(repo)])
    if "AssertionError: 0 != 1" not in old_test or "FAILED (failures=1)" not in old_test:
        raise RuntimeError("The old regression did not fail for the intended counting bug")
    if not re.search(r"^OK\s*$", new_test, re.MULTILINE):
        raise RuntimeError("The final regression did not pass")
    (ROOT / "results" / "history-before-unittest.log").write_text(old_test)
    (ROOT / "results" / "history-after-unittest.log").write_text(new_test)
    return (
        "REAL REGRESSION — repeated ingestion across two weeks\n"
        "Input: the SAME thread, ingested Nov 23 and Nov 30, 2026.\n"
        "Clock: Dec 2, 2026, fixed UTC-05:00 inside this test only.\n"
        "Version                  Threads   W48 ingested   W49 ingested\n"
        f"Before: intermediate 3a2     1           {old_counts['2026-W48']}              {old_counts['2026-W49']}\n"
        f"After: combined             1           {new_counts['2026-W48']}              {new_counts['2026-W49']}\n"
        "Required result: one event in EACH week; one unique thread.\n"
        "Before reproduces the missing-history bug; after preserves both events.\n"
        "SAME acceptance test: BEFORE = FAILED (0 != 1); AFTER = OK.\n"
        "This BEFORE is intermediate 3a2f0c4, not the original f016d9d.\n"
    )


def case_tests(repo: Path, log_dir: Path) -> str:
    output = capture(["-m", "unittest", "discover", "-s", "tests", "-v"], repo)
    (log_dir / "full-unittest.log").write_text(output, encoding="utf-8")
    match = re.search(r"Ran (\d+) tests? in ([^\n]+)", output)
    if match is None or not re.search(r"^OK\s*$", output, re.MULTILINE):
        raise RuntimeError("Could not verify a successful unittest summary")
    return (
        "COMBINED TEST SUITE — genuine unittest run\n"
        f"Ran {match.group(1)} tests in {match.group(2)}\nOK\n"
        "Full output: results/full-unittest.log\n"
        "Presentation helper assertions are separate from this test count.\n"
    )


def case_regression(repo: Path, log_dir: Path) -> str:
    """Run the unchanged two-issue acceptance suite on both code versions."""
    test = ROOT / "test_feature_acceptance.py"
    old = capture([str(test), "--repo", str(ROOT / "snapshots" / "original")], expected_exit=1)
    new = capture([str(test), "--repo", str(repo)])
    (log_dir / "features-before-unittest.log").write_text(old, encoding="utf-8")
    (log_dir / "features-after-unittest.log").write_text(new, encoding="utf-8")
    expected_names = (
        "test_issue23_private_publish_preview",
        "test_issue33_source_channel_and_events",
    )
    if (
        "FAILED (failures=2)" not in old
        or old.count("AssertionError: 2 != 0") != 2
        or "invalid choice: 'publish'" not in old
        or "unrecognized arguments: --by-source --by-channel --timeline" not in old
        or not re.search(r"^OK\s*$", new, re.MULTILINE)
        or "Ran 2 tests" not in new
    ):
        raise RuntimeError("Feature acceptance results did not match the required failure/pass reasons")
    summaries = ["SAME NEW ACCEPTANCE TESTS — unchanged file, original versus combined"]
    for heading, output, outcome in (
        ("BEFORE: original f016d9d", old, "FAIL"),
        ("AFTER: combined implementation", new, "ok"),
    ):
        summaries.append(heading)
        for name in expected_names:
            actual = next((line for line in output.splitlines() if line.startswith(name + " (")), "")
            if not actual.endswith("... " + outcome):
                raise RuntimeError(f"Missing actual test outcome for {name}: {actual}")
            summaries.append(actual)
        if outcome == "FAIL":
            summaries.append("AssertionError: 2 != 0 — publish is absent; extended stats flags are absent.")
            summaries.append("FAILED (failures=2)")
        else:
            summaries.append("Ran 2 tests; OK")
    summaries.append("Full actual unittest output: results/features-{before,after}-unittest.log")
    summaries.append("These two video acceptance tests are separate from the project test suite.")
    return "\n".join(summaries) + "\n"


def case_code(repo: Path, section: str) -> str:
    """Display identified, unedited excerpts from the actual selected source."""
    lines = ["PRODUCTION CODE — exact source excerpts; gaps explicitly labeled"]

    def excerpt(relative: str, start: str, stop: str, *, after: str = "") -> None:
        path = repo / relative
        source = path.read_text(encoding="utf-8").splitlines()
        offset = next((i for i, text in enumerate(source) if after and after in text), 0)
        first = next(i for i in range(offset, len(source)) if start in source[i])
        last = next(i for i in range(first, len(source)) if stop in source[i])
        lines.append(f"\n{relative}, lines {first + 1}–{last + 1}")
        lines.extend(f"{i + 1:4d}  {source[i]}" for i in range(first, last + 1))

    if section in ("publish", "all"):
        excerpt("src/thread_to_skill/cli.py", "plan = prepare_publish(", "custom_patterns=config.custom_redactions,", after="def cmd_publish(")
        lines.append("\nSeparate excerpt from the same function (intervening lines omitted):")
        excerpt("src/thread_to_skill/cli.py", "if not args.dry_run:", "result = publish_clawhub(plan)", after="def cmd_publish(")
    if section in ("stats", "all"):
        excerpt("src/thread_to_skill/store.py", "def add_thread(", "self.conn.execute(")
        lines.append("\nSeparate SQL excerpt in the same transaction (earlier SQL lines omitted):")
        excerpt("src/thread_to_skill/store.py", "ON CONFLICT(id) DO UPDATE SET", "title=excluded.title,", after="def add_thread(")
        lines.append("\nSeparate excerpt from the same transaction (remaining SQL and values omitted):")
        excerpt("src/thread_to_skill/store.py", 'self._insert_event(ts, "ingested", thread_id=thread.id)', 'self._insert_event(ts, "ingested", thread_id=thread.id)')
    return "\n".join(lines) + "\n"


def main() -> int:
    if sys.version_info < (3, 10):
        print("Use the EC602 course Python (3.10 or newer).", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("before", "after", "timeline", "regression", "code", "tests", "check"))
    parser.add_argument("--section", choices=("publish", "stats", "all"), default="all",
                        help="For code: choose the production source excerpt to explain.")
    parser.add_argument(
        "--after", type=Path, default=Path(os.environ.get("EC602_FINAL_REPO", ROOT.parent)),
        help="Combined checkout to test. Defaults to EC602_FINAL_REPO or the parent project.",
    )
    args = parser.parse_args()
    repo = args.after.expanduser().resolve()
    log_dir = ROOT / "results"
    log_dir.mkdir(exist_ok=True)
    try:
        checked = verify_snapshots()
        if not (repo / "src" / "thread_to_skill" / "cli.py").is_file():
            raise RuntimeError(f"No project source found at {repo}")
        cases = ("before", "after", "regression", "timeline", "code", "tests") if args.case == "check" else (args.case,)
        metadata = {
            "python": sys.version,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "source_files_checked": checked,
            "after_source": str(repo),
            "case": args.case,
        }
        (log_dir / "last-run.json").write_text(json.dumps(metadata, indent=2))
        for case in cases:
            if case == "before":
                output = case_before()
            elif case == "after":
                output = case_after(repo)
            elif case == "timeline":
                output = case_timeline(repo)
            elif case == "regression":
                output = case_regression(repo, log_dir)
            elif case == "code":
                output = case_code(repo, args.section)
            else:
                output = case_tests(repo, log_dir)
            name = f"code-{args.section}" if case == "code" else case
            (log_dir / f"{name}.txt").write_text(output, encoding="utf-8")
            print(output, flush=True)
        if args.case == "check":
            print("REHEARSAL CHECK PASSED: all historical and current expectations verified.")
        return 0
    except Exception as exc:
        message = f"DEMO FAILED: {type(exc).__name__}: {exc}"
        (log_dir / "failure.txt").write_text(message, encoding="utf-8")
        print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
