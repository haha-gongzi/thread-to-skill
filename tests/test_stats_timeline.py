import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from thread_to_skill.cli import main
from thread_to_skill.models import Message, Thread
from thread_to_skill.store import Store

SLACK = Path(__file__).resolve().parent / "fixtures" / "slack-export"
LOCAL_TIMEZONE = timezone(timedelta(hours=-5))


def _fixed_local_clock(utc_now):
    instant = datetime.fromisoformat(utc_now)

    class FixedLocalDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            value = cls.fromtimestamp(instant.timestamp(), LOCAL_TIMEZONE if tz is None else tz)
            return value.replace(tzinfo=None) if tz is None else value

        def astimezone(self, tz=None):
            return super().astimezone(LOCAL_TIMEZONE if tz is None else tz)

    # Store.stats_timeline imports datetime inside the method. Use a fixed local
    # offset so the test also works on platforms without time.tzset.
    return patch("datetime.datetime", FixedLocalDateTime)


class StatsTimelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def _record_ingest_and_distill(self, store, timestamp):
        thread = Thread.create(
            source="slack",
            channel="general",
            thread_key=timestamp,
            messages=[Message("m1", "2019-10-15T14:00:00Z", "member", "Run the test suite.")],
        )
        with _fixed_local_clock(timestamp):
            store.add_thread(thread)
            store.record_event("distilled", skill_slug="test-procedure", thread_id=thread.id)

    def _run_cli(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--home", str(self.root / "workspace"), *args])
        self.assertEqual(code, 0, stdout.getvalue() + stderr.getvalue())
        return stdout.getvalue()

    def test_timeline_keeps_twelve_ordered_iso_weeks_and_zero_buckets(self):
        store = Store(self.root / "index.db")
        self.addCleanup(store.close)
        for timestamp in (
            "2020-10-19T04:59:59+00:00",  # Local Sunday before the window.
            "2020-10-19T05:00:00+00:00",  # First Monday in the window.
            "2021-01-01T18:00:00+00:00",  # Calendar 2021, ISO year 2020.
            "2021-01-06T16:00:00+00:00",  # Current local week.
            "2021-01-11T05:00:00+00:00",  # Next local week.
        ):
            self._record_ingest_and_distill(store, timestamp)

        with _fixed_local_clock("2021-01-06T18:00:00+00:00"):
            store.record_event("feedback", skill_slug="test-procedure")
            timeline = store.stats_timeline()

        weeks = [f"2020-W{week}" for week in range(43, 54)] + ["2021-W01"]
        populated = {"2020-W43", "2020-W53", "2021-W01"}
        self.assertEqual(list(timeline), weeks)
        self.assertEqual(timeline, {
            week: {"ingested": int(week in populated), "distilled": int(week in populated)}
            for week in weeks
        })

    def test_utc_monday_rolls_over_only_at_local_monday(self):
        store = Store(self.root / "index.db")
        self.addCleanup(store.close)
        local_sunday = "2024-01-08T04:59:59+00:00"
        local_monday = "2024-01-08T05:00:00+00:00"
        self._record_ingest_and_distill(store, local_sunday)
        self._record_ingest_and_distill(store, local_monday)

        with _fixed_local_clock(local_sunday):
            sunday_timeline = store.stats_timeline()
        with _fixed_local_clock(local_monday):
            monday_timeline = store.stats_timeline()

        self.assertEqual(list(sunday_timeline)[-1], "2024-W01")
        self.assertEqual(sunday_timeline["2024-W01"], {"ingested": 1, "distilled": 1})
        self.assertEqual(list(monday_timeline)[-2:], ["2024-W01", "2024-W02"])
        self.assertEqual(monday_timeline["2024-W01"], {"ingested": 1, "distilled": 1})
        self.assertEqual(monday_timeline["2024-W02"], {"ingested": 1, "distilled": 1})

    def test_reingest_moves_thread_to_latest_week_and_redistill_keeps_both_events(self):
        with _fixed_local_clock("2026-11-04T18:00:00+00:00"):
            self._run_cli("init", "--provider", "offline")
            first, = json.loads(self._run_cli("ingest", str(SLACK), "--json"))
            first_skill = json.loads(
                self._run_cli("distill", first["id"], "--provider", "offline", "--json")
            )

        with _fixed_local_clock("2026-11-11T18:00:00+00:00"):
            second, = json.loads(self._run_cli("ingest", str(SLACK), "--json"))
            second_skill = json.loads(self._run_cli(
                "distill", second["id"], "--provider", "offline", "--on-duplicate", "merge", "--json"
            ))
            stats = json.loads(self._run_cli("stats", "--timeline", "--json"))

        self.assertEqual(second["id"], first["id"])
        self.assertEqual(second_skill["slug"], first_skill["slug"])
        self.assertEqual(second_skill["version"], 2)
        self.assertEqual(stats["threads"], 1)
        self.assertEqual(stats["skills"], 1)
        self.assertEqual(
            {week: counts for week, counts in stats["timeline"].items() if any(counts.values())},
            {
                "2026-W45": {"ingested": 0, "distilled": 1},
                "2026-W46": {"ingested": 1, "distilled": 1},
            },
        )


if __name__ == "__main__":
    unittest.main()
