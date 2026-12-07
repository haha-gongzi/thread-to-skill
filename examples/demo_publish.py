
"""Offline demonstration of EC602 Issue #23."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    command = [sys.executable, "-m", "thread_to_skill", *args]

    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=120,
    )

    return result.stdout


def section(number, title):
    print("\n" + "=" * 60)
    print(f"STEP {number}: {title}")
    print("=" * 60)


def main():
    print("EC602 FINAL PROJECT DEMONSTRATION")
    print("Issue #23: Skill Publishing and Importing")
    print("Mode: Offline demonstration")

    with tempfile.TemporaryDirectory() as temp:
        home = str(Path(temp) / "workspace")

        section(1, "Initialize workspace")
        print(run("--home", home, "init"))

        section(2, "Ingest sample conversation")
        print(run(
            "--home", home,
            "ingest", "tests/fixtures/slack-export",
            "--format", "slack",
        ))

        section(3, "Generate reusable skill")
        print(run(
            "--home", home,
            "distill", "latest",
            "--provider", "offline",
            "--slug", "issue23-demo",
        ))

        section(4, "List available skills")
        print(run("--home", home, "list"))

        section(5, "Private GitHub publication")
        output = run(
            "--home", home,
            "publish", "issue23-demo",
            "--dry-run", "--json",
        )

        plan = json.loads(output)

        assert plan["private"] is True
        assert plan["dry_run"] is True
        assert set(plan["files"]) == {
            "README.md",
            "SKILL.md",
            "metadata.json",
        }

        print(output)

        section(6, "Explicit public publication")
        output = run(
            "--home", home,
            "publish", "issue23-demo",
            "--public", "--dry-run", "--json",
        )

        assert json.loads(output)["private"] is False
        print(output)

        section(7, "ClawHub publication preview")
        output = run(
            "--home", home,
            "publish", "issue23-demo",
            "--target", "clawhub",
            "--public", "--dry-run", "--json",
        )

        assert json.loads(output)["target"] == "clawhub"
        print(output)

        section(8, "Import command")
        print(run("import", "--help"))

    section(9, "Run automated tests")

    subprocess.run(
        [
            sys.executable,
            "-m", "unittest",
            "discover", "-s", "tests", "-v",
        ],
        cwd=ROOT,
        check=True,
        timeout=120,
    )

    print("\n" + "=" * 60)
    print("DEMONSTRATION COMPLETED SUCCESSFULLY")
    print("No real remote publication was performed.")
    print("=" * 60)


if __name__ == "__main__":
    main()
