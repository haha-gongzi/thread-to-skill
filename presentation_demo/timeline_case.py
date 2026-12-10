"""Replay the real repeated-ingestion regression against two snapshots.

The BEFORE snapshot is the intermediate 3a2f0c4 implementation, not the
original f016d9d baseline. The system clock is fixed only inside this test
process; no production source or database timestamps are rewritten.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from stats_case import check


LOCAL_ZONE = timezone(timedelta(hours=-5))


def fixed_clock(utc_time: str):
    """Make the local ISO-week calculation independent of the host clock."""
    instant = datetime.fromisoformat(utc_time)

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            value = cls.fromtimestamp(
                instant.timestamp(), LOCAL_ZONE if tz is None else tz,
            )
            return value.replace(tzinfo=None) if tz is None else value

        def astimezone(self, tz=None):
            return super().astimezone(LOCAL_ZONE if tz is None else tz)

    return patch("datetime.datetime", FixedDateTime)


def run_case(repo: Path, expect: str) -> dict:
    """Record two genuine ingestions of the same synthetic thread."""
    source = (repo / "src").resolve()
    check(source.is_dir(), f"Missing source directory: {source}")
    check("thread_to_skill" not in sys.modules, "Use a fresh Python process")
    sys.path.insert(0, str(source))

    import thread_to_skill
    from thread_to_skill.models import Message, Thread
    from thread_to_skill.store import Store

    imported = Path(thread_to_skill.__file__).resolve()
    check(imported.is_relative_to(source), "Wrong code snapshot was imported")
    thread = Thread.create(
        source="slack",
        channel="general",
        thread_key="ec602-synthetic-repeated-ingestion",
        messages=[Message(
            "demo-message", "2026-11-20T18:00:00Z", "demo-member",
            "Run the synthetic calibration test and record its result.",
        )],
    )
    with tempfile.TemporaryDirectory(prefix="ec602-timeline-demo-") as temp:
        store = Store(Path(temp) / "index.db")
        try:
            with fixed_clock("2026-11-23T18:00:00+00:00"):
                store.add_thread(thread)
            with fixed_clock("2026-11-30T18:00:00+00:00"):
                store.add_thread(thread)
            with fixed_clock("2026-12-02T18:00:00+00:00"):
                timeline = store.stats_timeline()
                stats = store.stats()
            observed = {
                week: timeline[week]["ingested"]
                for week in ("2026-W48", "2026-W49")
            }
            expected = (
                {"2026-W48": 0, "2026-W49": 1}
                if expect == "before"
                else {"2026-W48": 1, "2026-W49": 1}
            )
            check(stats["threads"] == 1,
                  f"Expected one unique indexed thread: {stats}")
            check(observed == expected,
                  f"Unexpected result for {expect}: {observed}; expected {expected}")
            check(sum(x["ingested"] for x in timeline.values()) == sum(expected.values()),
                  f"Unexpected additional ingestion events: {timeline}")
            check(sum(x["distilled"] for x in timeline.values()) == 0,
                  "This case performs no skill saves")
            return {
                "case": "repeated_ingestion_regression",
                "expected_snapshot": expect,
                "before_reference": "intermediate 3a2f0c4, not original f016d9d",
                "code_path": str(imported),
                "clock": "2026-12-02 13:00, fixed UTC-05:00",
                "input": "One thread, ingested on Nov 23 and again on Nov 30",
                "unique_indexed_threads": 1,
                "ingestion_operations": 2,
                "observed_ingestion_counts": observed,
                "required_ingestion_counts": {"2026-W48": 1, "2026-W49": 1},
                "retains_both_events": observed == {"2026-W48": 1, "2026-W49": 1},
            }
        finally:
            store.close()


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
        label = "intermediate 3a2f0c4" if args.expect == "before" else "combined implementation"
        print(f"TIMELINE REGRESSION — {args.expect.upper()} ({label})")
        print("Input: same thread, two ingestions; Nov 23 and Nov 30")
        print("Test clock: Dec 2, 2026; UTC-05:00")
        print("Unique indexed threads: 1")
        observed = result["observed_ingestion_counts"]
        print(f"Ingestion events: 2026-W48={observed['2026-W48']}, 2026-W49={observed['2026-W49']}")
        print("Required: one event in each week")
        print("PASS: history preserved" if result["retains_both_events"]
              else "EXPECTED OLD BUG: the first week's ingestion is missing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
