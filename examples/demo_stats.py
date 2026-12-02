"""Demonstrate EC602 statistics with synthetic exports and a temporary workspace."""

import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
BREAKDOWNS = ("--by-source", "--by-channel", "--timeline")


def run_cli(workspace: Path, *args: str) -> str:
    command = [sys.executable, "-m", "thread_to_skill", "--home", str(workspace), *args]
    print(f"\n$ {shlex.join(command)}", flush=True)
    result = subprocess.run(command, stdout=subprocess.PIPE, text=True)
    print(result.stdout, end="", flush=True)
    result.check_returncode()
    return result.stdout


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="ec602-stats-") as temporary:
        workspace = Path(temporary) / "workspace"
        run_cli(workspace, "init", "--provider", "offline")

        print("\nEmpty workspace")
        run_cli(workspace, "stats", *BREAKDOWNS)

        exports = (
            FIXTURES / "slack-export",
            FIXTURES / "discord" / "incidents.json",
        )
        thread_ids = []
        for export in exports:
            threads = json.loads(
                run_cli(workspace, "ingest", str(export), "--channel", "general", "--json")
            )
            thread_ids.extend(thread["id"] for thread in threads)

        print("\nThreads before distillation")
        run_cli(workspace, "stats", "--by-source", "--by-channel")
        for thread_id in thread_ids:
            run_cli(workspace, "distill", thread_id, "--provider", "offline")

        print("\nWorkspace after offline distillation")
        run_cli(workspace, "stats", *BREAKDOWNS)
        run_cli(workspace, "stats", *BREAKDOWNS, "--json")
        run_cli(workspace, "validate", "--all")


if __name__ == "__main__":
    main()
