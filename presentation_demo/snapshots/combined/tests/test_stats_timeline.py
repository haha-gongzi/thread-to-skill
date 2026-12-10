import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from thread_to_skill.cli import main
from thread_to_skill.models import Message, Thread
from thread_to_skill.store import Store
from thread_to_skill.util import atomic_write_json

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SLACK = FIXTURES / "slack-export"
JSONL = FIXTURES / "generic" / "threads.jsonl"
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
        self.workspace = self.root / "workspace"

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

    def _run_cli(self, *args, expected_code=0):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--home", str(self.workspace), *args])
        self.assertEqual(code, expected_code, stdout.getvalue() + stderr.getvalue())
        return stdout.getvalue()

    def _timeline_stats(self):
        return json.loads(self._run_cli("stats", "--timeline", "--json"))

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

    def test_reingest_and_redistill_count_each_successful_operation(self):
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
                "2026-W45": {"ingested": 1, "distilled": 1},
                "2026-W46": {"ingested": 1, "distilled": 1},
            },
        )

    def test_reingest_in_one_week_counts_twice_with_one_indexed_thread(self):
        with _fixed_local_clock("2026-11-04T18:00:00+00:00"):
            self._run_cli("init", "--provider", "offline")
            first = json.loads(self._run_cli("ingest", str(SLACK), "--json"))
            second = json.loads(self._run_cli("ingest", str(SLACK), "--json"))
            stats = self._timeline_stats()

        self.assertEqual(first, second)
        self.assertEqual(stats["threads"], 1)
        self.assertEqual(stats["timeline"]["2026-W45"], {"ingested": 2, "distilled": 0})

    def test_batch_ingest_records_each_thread(self):
        with _fixed_local_clock("2026-11-04T18:00:00+00:00"):
            self._run_cli("init", "--provider", "offline")
            threads = json.loads(self._run_cli("ingest", str(JSONL), "--json"))
            stats = self._timeline_stats()

        self.assertEqual(len(threads), 2)
        self.assertEqual(stats["threads"], 2)
        self.assertEqual(stats["timeline"]["2026-W45"], {"ingested": 2, "distilled": 0})
        with closing(Store(self.workspace / "index.db")) as store:
            self.assertCountEqual(
                [event["thread_id"] for event in store.list_events() if event["kind"] == "ingested"],
                [thread["id"] for thread in threads],
            )

    def test_batch_write_failure_keeps_only_earlier_successful_ingest(self):
        def write_normalized_thread(path, data):
            if data["thread_key"] == "key-rotation":
                raise FileNotFoundError("synthetic normalized write failure")
            atomic_write_json(path, data)

        with _fixed_local_clock("2026-11-04T18:00:00+00:00"):
            self._run_cli("init", "--provider", "offline")
            with patch("thread_to_skill.cli.atomic_write_json", side_effect=write_normalized_thread):
                output = self._run_cli("ingest", str(JSONL), "--json", expected_code=1)
            stats = self._timeline_stats()

        self.assertIn("synthetic normalized write failure", output)
        self.assertEqual(stats["threads"], 1)
        self.assertEqual(stats["timeline"]["2026-W45"], {"ingested": 1, "distilled": 0})
        with closing(Store(self.workspace / "index.db")) as store:
            thread, = store.list_threads()
            event, = store.list_events()
            self.assertEqual((event["kind"], event["thread_id"]), ("ingested", thread["id"]))
        normalized, = (self.workspace / "threads").glob("*.json")
        self.assertEqual(json.loads(normalized.read_text())["thread_key"], "oncall-rotation")

    def test_ingest_commit_failure_rolls_back_thread_update_and_event(self):
        with closing(Store(self.root / "index.db")) as store:
            thread = Thread.create(source="slack", channel="general", thread_key="fixture", messages=[])
            with _fixed_local_clock("2026-11-04T18:00:00+00:00"):
                store.add_thread(thread)
            original_row = dict(store.get_thread_row(thread.id))
            original_events = store.list_events()
            event, = original_events
            self.assertEqual((event["kind"], event["thread_id"]), ("ingested", thread.id))
            self.assertEqual(event["ts"], original_row["ingested_at"])

            # The trigger lets both inserts complete before the deferred constraint fails on commit.
            store.conn.executescript("""
                PRAGMA foreign_keys = ON;
                CREATE TABLE commit_tripwire (
                    thread_id TEXT REFERENCES threads(id) DEFERRABLE INITIALLY DEFERRED
                );
                CREATE TRIGGER fail_ingest_commit
                AFTER INSERT ON events WHEN NEW.kind = 'ingested'
                BEGIN
                    INSERT INTO commit_tripwire VALUES ('missing-thread');
                END;
            """)
            with _fixed_local_clock("2026-11-11T18:00:00+00:00"):
                with self.assertRaises(sqlite3.IntegrityError):
                    store.add_thread(replace(thread, title="Uncommitted change"))

            self.assertFalse(store.conn.in_transaction)
            self.assertEqual(dict(store.get_thread_row(thread.id)), original_row)
            self.assertEqual(store.list_events(), original_events)

    def test_timeline_counts_only_successful_skill_saves(self):
        with _fixed_local_clock("2026-11-04T18:00:00+00:00"):
            self._run_cli("init", "--provider", "offline")
            thread, = json.loads(self._run_cli("ingest", str(SLACK), "--json"))
            distill = ("distill", thread["id"], "--provider", "offline", "--json")
            self._run_cli(*distill, "--dry-run")
            with patch.object(Store, "save_skill", side_effect=FileNotFoundError("synthetic skill save failure")):
                output = self._run_cli(*distill, expected_code=1)
            before_save = self._timeline_stats()

            new_skill = json.loads(self._run_cli(*distill))
            self._run_cli(*distill, "--on-duplicate", "skip", expected_code=2)
            after_skip = self._timeline_stats()
            merged_skill = json.loads(self._run_cli(*distill, "--on-duplicate", "merge"))
            after_merge = self._timeline_stats()

        self.assertIn("synthetic skill save failure", output)
        self.assertEqual(before_save["skills"], 0)
        self.assertEqual(before_save["timeline"]["2026-W45"], {"ingested": 1, "distilled": 0})
        self.assertEqual(new_skill["version"], 1)
        self.assertEqual(after_skip["skills"], 1)
        self.assertEqual(after_skip["timeline"]["2026-W45"], {"ingested": 1, "distilled": 1})
        self.assertEqual((merged_skill["slug"], merged_skill["version"]), (new_skill["slug"], 2))
        self.assertEqual(after_merge["skills"], 1)
        self.assertEqual(after_merge["timeline"]["2026-W45"], {"ingested": 1, "distilled": 2})

    def test_legacy_stats_keep_distilled_history_and_only_count_new_ingests(self):
        with _fixed_local_clock("2026-11-04T18:00:00+00:00"):
            self._run_cli("init", "--provider", "offline")
            thread, = json.loads(self._run_cli("ingest", str(SLACK), "--json"))
            self._run_cli("distill", thread["id"], "--provider", "offline", "--json")

        # Model the legacy database with the existing index and its actual distilled event.
        with closing(Store(self.workspace / "index.db")) as store, store.conn:
            store.conn.execute("DELETE FROM events WHERE kind = 'ingested'")

        with _fixed_local_clock("2026-11-11T18:00:00+00:00"):
            legacy = self._timeline_stats()
            self.assertEqual(legacy, self._timeline_stats())
            text = self._run_cli("stats", "--timeline")
            self._run_cli("ingest", str(SLACK), "--json")
            after_reingest = self._timeline_stats()
            self.assertEqual(after_reingest, self._timeline_stats())

        self.assertIn("recorded events only", text.lower())
        self.assertEqual((legacy["threads"], legacy["skills"]), (1, 1))
        self.assertEqual(legacy["timeline"]["2026-W45"], {"ingested": 0, "distilled": 1})
        self.assertEqual(legacy["timeline"]["2026-W46"], {"ingested": 0, "distilled": 0})
        self.assertEqual((after_reingest["threads"], after_reingest["skills"]), (1, 1))
        self.assertEqual(after_reingest["timeline"]["2026-W45"], {"ingested": 0, "distilled": 1})
        self.assertEqual(after_reingest["timeline"]["2026-W46"], {"ingested": 1, "distilled": 0})
        with closing(Store(self.workspace / "index.db")) as store:
            self.assertCountEqual([event["kind"] for event in store.list_events()], ["ingested", "distilled"])


if __name__ == "__main__":
    unittest.main()
