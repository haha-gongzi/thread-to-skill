#!/usr/bin/env python3
"""Run identical feature requirements against either historical CLI.

Only the shared CLI is imported. Missing commands therefore fail the intended
success assertion, rather than failing while importing a new implementation.
These video acceptance tests remain separate from the project's 90-test suite.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


REPO: Path
CLI_MAIN = None


class FeatureAcceptance(unittest.TestCase):
    """Express the same required outcomes for the old and combined versions."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="ec602-feature-")
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name) / "workspace"
        self.fixtures = REPO / "tests" / "fixtures"
        self.call_ok("init", "--provider", "offline")

    def invoke(self, *args: str) -> tuple[int, str, str]:
        """Retain argparse's genuine exit code for a useful failed assertion."""
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            try:
                status = CLI_MAIN(["--home", str(self.home), *args])
            except SystemExit as exc:
                status = int(exc.code or 0)
        return status, output.getvalue(), errors.getvalue()

    def call_ok(self, *args: str) -> str:
        status, output, errors = self.invoke(*args)
        self.assertEqual(status, 0, f"Expected command success: {args!r}\n{errors}{output}")
        return output

    def test_issue23_private_publish_preview(self) -> None:
        # The preview must work without contacting a publication service.
        with patch("subprocess.run", side_effect=AssertionError("External process")) as process, \
             patch("socket.socket.connect", side_effect=AssertionError("Network access")) as network:
            self.call_ok("ingest", str(self.fixtures / "slack-export"), "--format", "slack")
            self.call_ok("distill", "latest", "--provider", "offline", "--slug", "video-preview")
            output = self.call_ok("publish", "video-preview", "--dry-run", "--json")
            preview = json.loads(output)
            self.assertIs(preview["private"], True)
            self.assertIs(preview["dry_run"], True)
            self.assertEqual(set(preview["files"]), {"README.md", "SKILL.md", "metadata.json"})
            process.assert_not_called()
            network.assert_not_called()

    def test_issue33_source_channel_and_events(self) -> None:
        # Repeated operations retain object totals while increasing activity.
        thread_ids = {}
        for fixture in (self.fixtures / "slack-export", self.fixtures / "discord" / "incidents.json"):
            threads = json.loads(self.call_ok("ingest", str(fixture), "--channel", "general", "--json"))
            self.assertEqual(len(threads), 1)
            thread = threads[0]
            thread_ids[thread["source"]] = thread["id"]
            self.call_ok("distill", thread["id"], "--provider", "offline")
        self.call_ok("ingest", str(self.fixtures / "slack-export"), "--channel", "general")
        self.call_ok("distill", thread_ids["slack"], "--provider", "offline", "--on-duplicate", "merge")
        totals = json.loads(self.call_ok("stats", "--json"))
        self.assertEqual((totals["threads"], totals["skills"]), (2, 2))
        result = json.loads(self.call_ok("stats", "--by-source", "--by-channel", "--timeline", "--json"))
        self.assertEqual(result["by_source"], {
            "discord": {"threads": 1, "skills": 1},
            "slack": {"threads": 1, "skills": 1},
        })
        self.assertEqual(result["by_channel"], [
            {"source": "discord", "channel": "general", "threads": 1, "skills": 1},
            {"source": "slack", "channel": "general", "threads": 1, "skills": 1},
        ])
        weeks = result["timeline"]
        self.assertEqual(len(weeks), 12)
        self.assertEqual(sum(week["ingested"] for week in weeks.values()), 3)
        self.assertEqual(sum(week["distilled"] for week in weeks.values()), 3)


def main() -> None:
    """Select the source before importing it; one interpreter per version."""
    global REPO, CLI_MAIN
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    args = parser.parse_args()
    REPO = args.repo.expanduser().resolve()
    source = REPO / "src"
    sys.path.insert(0, str(source))
    import thread_to_skill.cli as cli
    if not Path(cli.__file__).resolve().is_relative_to(source):
        raise RuntimeError("Wrong source snapshot imported")
    CLI_MAIN = cli.main
    unittest.main(argv=[sys.argv[0]], verbosity=2)


if __name__ == "__main__":
    main()
