"""One unchanged acceptance test, expected RED on 3a2 and GREEN on combined.

Run this file against either snapshot using --repo. This standalone rehearsal
test is outside the project's own tests and is not part of the 90-test count.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile
import unittest

from timeline_case import fixed_clock


class HistoryAcceptance(unittest.TestCase):
    def test_reingestion_preserves_each_successful_week(self) -> None:
        from thread_to_skill.models import Message, Thread
        from thread_to_skill.store import Store

        thread = Thread.create(
            source="slack", channel="general",
            thread_key="ec602-repeat-ingestion-acceptance",
            messages=[Message(
                "synthetic-message", "2026-11-20T18:00:00Z", "demo-member",
                "Run the synthetic calibration test and record the result.",
            )],
        )
        with tempfile.TemporaryDirectory(prefix="ec602-history-test-") as temp:
            store = Store(Path(temp) / "index.db")
            try:
                with fixed_clock("2026-11-23T18:00:00+00:00"):
                    store.add_thread(thread)
                with fixed_clock("2026-11-30T18:00:00+00:00"):
                    store.add_thread(thread)
                with fixed_clock("2026-12-02T18:00:00+00:00"):
                    timeline = store.stats_timeline()
                    self.assertEqual(store.stats()["threads"], 1)
                self.assertEqual(
                    timeline["2026-W48"]["ingested"], 1,
                    "Re-ingestion must retain the earlier successful event",
                )
                self.assertEqual(timeline["2026-W49"]["ingested"], 1)
            finally:
                store.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    options = parser.parse_args()
    source = (options.repo.expanduser().resolve() / "src")
    sys.path.insert(0, str(source))
    import thread_to_skill
    if not Path(thread_to_skill.__file__).resolve().is_relative_to(source):
        raise RuntimeError("The wrong code snapshot was imported")
    unittest.main(argv=[sys.argv[0], "-v"])
