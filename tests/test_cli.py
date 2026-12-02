import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from thread_to_skill.cli import main
from thread_to_skill.config import Config
from thread_to_skill.models import Thread
from thread_to_skill.store import Store

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SLACK = FIXTURES / "slack-export"
DISCORD = FIXTURES / "discord" / "incidents.json"


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / ".thread2skill"
        self.project = self.root / "project"
        self.project.mkdir()

    def run_cli(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--home", str(self.home), *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def init_and_distill(self):
        code, _, _ = self.run_cli("init", "--provider", "offline")
        self.assertEqual(code, 0)
        code, output, _ = self.run_cli("ingest", str(SLACK), "--json")
        self.assertEqual(code, 0)
        threads = json.loads(output)
        self.assertEqual(len(threads), 1)
        thread_id = threads[0]["id"]
        code, output, _ = self.run_cli("distill", thread_id, "--provider", "offline", "--json")
        self.assertEqual(code, 0)
        return thread_id, json.loads(output)

    def test_init_creates_workspace(self):
        code, output, _ = self.run_cli("init", "--provider", "offline")
        self.assertEqual(code, 0)
        self.assertTrue((self.home / "config.json").exists())
        self.assertTrue((self.home / "skills").is_dir())
        self.assertIn("initialized", output)

    def test_init_is_idempotent_without_force(self):
        self.run_cli("init")
        code, output, _ = self.run_cli("init")
        self.assertEqual(code, 0)
        self.assertIn("already exists", output)

    def test_ingest_redacts_and_indexes(self):
        self.run_cli("init", "--provider", "offline")
        code, output, _ = self.run_cli("ingest", str(SLACK), "--json")
        self.assertEqual(code, 0)
        threads = json.loads(output)
        self.assertEqual(threads[0]["messages"], 10)
        normalized = self.home / "threads" / f"{threads[0]['id']}.json"
        content = normalized.read_text(encoding="utf-8")
        self.assertNotIn("ghp_FAKE", content)
        self.assertNotIn("priya.nair@acme.example", content)
        self.assertIn("[redacted-github-token]", content)

    def test_end_to_end(self):
        thread_id, skill = self.init_and_distill()
        self.assertEqual(skill["slug"], skill["name"])
        self.assertEqual(skill["version"], 1)
        self.assertIn("engineering/", skill["category"])
        self.assertTrue((Path(skill["path"]) / "SKILL.md").exists())

        code, output, _ = self.run_cli("validate", "--all")
        self.assertEqual(code, 0)
        self.assertIn("0 error", output)

        code, output, _ = self.run_cli("list", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(output)), 1)

        code, output, _ = self.run_cli("show", skill["slug"], "--raw")
        self.assertEqual(code, 0)
        self.assertIn("## Procedure", output)
        self.assertNotIn("ghp_FAKE", output)

        code, output, _ = self.run_cli("suggest", "integration tests are flaky with postgres", "--threshold", "0.0")
        self.assertEqual(code, 0)
        self.assertIn(skill["slug"], output)

        code, output, _ = self.run_cli("feedback", skill["slug"], "--outcome", "worked")
        self.assertEqual(code, 0)
        self.assertIn("confidence", output)

        code, output, _ = self.run_cli("search", "integration")
        self.assertEqual(code, 0)
        self.assertIn(skill["slug"], output)

        code, output, _ = self.run_cli("stats", "--json")
        self.assertEqual(code, 0)
        stats = json.loads(output)
        self.assertEqual(stats["threads"], 1)
        self.assertEqual(stats["skills"], 1)

    def test_stats_by_source(self):
        self.init_and_distill()

        code, output, _ = self.run_cli(
            "stats", "--by-source", "--json"
        )
        self.assertEqual(code, 0)
        stats = json.loads(output)
        self.assertEqual(
            stats["by_source"],
            {"slack": {"threads": 1, "skills": 1}}
        )

    def test_stats_by_channel(self):
        self.init_and_distill()

        code, output, _ = self.run_cli(
            "stats", "--by-channel", "--json"
        )
        self.assertEqual(code, 0)
        stats = json.loads(output)
        self.assertEqual(
            stats["by_channel"],
            [{"source": "slack", "channel": "engineering", "threads": 1, "skills": 1}]
        )

    def test_stats_regression_empty_text_offers_ingest(self):
        code, _, stderr = self.run_cli("init", "--provider", "offline")
        self.assertEqual((code, stderr), (0, ""))

        code, output, stderr = self.run_cli(
            "stats", "--by-source", "--by-channel", "--timeline"
        )

        self.assertEqual((code, stderr), (0, ""))
        self.assertIn("t2s ingest <path>", output)
        for heading in ("By source", "By channel", "Timeline"):
            self.assertNotIn(heading, output)

    def test_stats_regression_same_channel_name_across_sources(self):
        code, _, stderr = self.run_cli("init", "--provider", "offline")
        self.assertEqual((code, stderr), (0, ""))
        skill_slugs = set()
        for source, export in (("slack", SLACK), ("discord", DISCORD)):
            code, output, stderr = self.run_cli(
                "ingest", str(export), "--channel", "general", "--json"
            )
            self.assertEqual((code, stderr), (0, ""))
            thread, = json.loads(output)
            self.assertEqual((thread["source"], thread["channel"]), (source, "general"))
            code, output, stderr = self.run_cli(
                "distill", thread["id"], "--provider", "offline", "--on-duplicate", "new", "--json"
            )
            self.assertEqual((code, stderr), (0, ""))
            skill_slugs.add(json.loads(output)["slug"])
        self.assertEqual(len(skill_slugs), 2)

        code, output, stderr = self.run_cli("stats", "--by-channel", "--json")

        self.assertEqual((code, stderr), (0, ""))
        self.assertEqual(json.loads(output)["by_channel"], [
            {"source": "discord", "channel": "general", "threads": 1, "skills": 1},
            {"source": "slack", "channel": "general", "threads": 1, "skills": 1},
        ])

    def test_stats_group_attribution_and_order(self):
        first_thread_id, first_skill = self.init_and_distill()
        store = Store(Config.load(self.home).db_path)
        self.addCleanup(store.close)
        thread_ids = {}
        for source, channel in (
            ("slack", "engineering"),
            ("slack", "general"),
            ("discord", "ops"),
            ("discord", "general"),
            ("whatsapp", "release"),
        ):
            thread = Thread.create(source=source, channel=channel, thread_key="fixture", messages=[])
            store.add_thread(thread)
            thread_ids[(source, channel)] = thread.id

        skill = store.get_skill(first_skill["slug"])
        self.assertIsNotNone(skill)
        discord_general = thread_ids[("discord", "general")]
        store.save_skill(replace(skill, source_threads=[
            first_thread_id,
            first_thread_id,
            thread_ids[("slack", "engineering")],
            thread_ids[("slack", "general")],
            discord_general,
            "unknown-thread",
        ]))
        store.save_skill(replace(skill, slug="fixture-general", source_threads=[discord_general]))
        store.save_skill(replace(skill, slug="fixture-ops", source_threads=[thread_ids[("discord", "ops")]]))

        code, output, stderr = self.run_cli("stats", "--by-source", "--by-channel", "--json")
        self.assertEqual((code, stderr), (0, ""))
        stats = json.loads(output)
        self.assertEqual((stats["threads"], stats["skills"]), (6, 3))
        self.assertEqual(stats["by_source"], {
            "slack": {"threads": 3, "skills": 1},
            "discord": {"threads": 2, "skills": 3},
            "whatsapp": {"threads": 1, "skills": 0},
        })
        self.assertEqual(stats["by_channel"], [
            {"source": "discord", "channel": "general", "threads": 1, "skills": 2},
            {"source": "discord", "channel": "ops", "threads": 1, "skills": 1},
            {"source": "slack", "channel": "engineering", "threads": 2, "skills": 1},
            {"source": "slack", "channel": "general", "threads": 1, "skills": 1},
            {"source": "whatsapp", "channel": "release", "threads": 1, "skills": 0},
        ])

        code, output, stderr = self.run_cli("stats", "--by-source", "--by-channel")
        self.assertEqual((code, stderr), (0, ""))
        self.assertIn("By source", output)
        self.assertIn("By channel", output)
        self.assertRegex(output, r"(?m)^SOURCE +CHANNEL +THREADS +SKILLS$")
        self.assertRegex(output, r"(?m)^discord +general +1 +2$")
        self.assertRegex(output, r"(?m)^slack +general +1 +1$")

    def test_stats_threads_without_skills(self):
        self.assertEqual(self.run_cli("init", "--provider", "offline")[0], 0)
        self.assertEqual(self.run_cli("ingest", str(SLACK))[0], 0)

        code, output, stderr = self.run_cli("stats", "--by-source", "--by-channel", "--timeline")

        self.assertEqual((code, stderr), (0, ""))
        self.assertIn("threads 1 · skills 0", output)
        self.assertIn("By source", output)
        self.assertIn("By channel", output)
        self.assertIn("Timeline", output)
        self.assertRegex(output, r"(?m)^slack +1 +0$")
        self.assertRegex(output, r"(?m)^slack +engineering +1 +0$")
        self.assertNotIn("Workspace is empty", output)

    def test_stats_timeline(self):
        self.init_and_distill()

        code, output, _ = self.run_cli(
            "stats", "--timeline", "--json"
        )
        self.assertEqual(code, 0)
        timeline = json.loads(output)["timeline"]

        self.assertEqual(len(timeline), 12)
        self.assertEqual(
            sum(item["ingested"] for item in timeline.values()), 1
        )
        self.assertEqual(
            sum(item["distilled"] for item in timeline.values()), 1
        )

    def test_stats_empty_workspace(self):
        self.run_cli("init", "--provider", "offline")

        code, output, _ = self.run_cli(
            "stats", "--by-source", "--by-channel",
            "--timeline", "--json"
        )
        self.assertEqual(code, 0)
        stats = json.loads(output)

        self.assertEqual(stats["threads"], 0)
        self.assertEqual(stats["skills"], 0)
        self.assertEqual(stats["by_status"], {})
        self.assertEqual(stats["by_category"], {})
        self.assertEqual(stats["by_source"], {})
        self.assertEqual(stats["by_channel"], [])
        self.assertEqual(len(stats["timeline"]), 12)

        for item in stats["timeline"].values():
            self.assertEqual(item["ingested"], 0)
            self.assertEqual(item["distilled"], 0)

    def test_stats_combined_flags(self):
        _, skill = self.init_and_distill()
        code, output, stderr = self.run_cli("stats", "--json")
        self.assertEqual((code, stderr), (0, ""))
        base = json.loads(output)
        self.assertEqual(base, {
            "threads": 1,
            "skills": 1,
            "by_status": {skill["status"]: 1},
            "by_category": {skill["category"]: 1},
        })

        flags = {"by_source": "--by-source", "by_channel": "--by-channel", "timeline": "--timeline"}
        timeline = {"2026-W49": {"ingested": 1, "distilled": 1}}
        # Test flag selection independently of week rollover between CLI calls.
        with patch.object(Store, "stats_timeline", return_value=timeline):
            code, output, stderr = self.run_cli("stats", *flags.values(), "--json")
            self.assertEqual((code, stderr), (0, ""))
            combined = json.loads(output)
            self.assertEqual(combined.keys(), base.keys() | flags.keys())
            self.assertEqual(combined["timeline"], timeline)

            for key, flag in flags.items():
                with self.subTest(flag=flag):
                    code, output, stderr = self.run_cli("stats", flag, "--json")
                    self.assertEqual((code, stderr), (0, ""))
                    self.assertEqual(json.loads(output), {**base, key: combined[key]})

    def test_duplicate_merge_increments_version(self):
        thread_id, first = self.init_and_distill()
        code, output, _ = self.run_cli(
            "distill", thread_id, "--provider", "offline", "--on-duplicate", "merge", "--json"
        )
        self.assertEqual(code, 0)
        merged = json.loads(output)
        self.assertEqual(merged["slug"], first["slug"])
        self.assertEqual(merged["version"], 2)
        code, output, _ = self.run_cli("list", "--json")
        self.assertEqual(len(json.loads(output)), 1)

    def test_duplicate_skip(self):
        thread_id, first = self.init_and_distill()
        code, output, _ = self.run_cli(
            "distill", thread_id, "--provider", "offline", "--on-duplicate", "skip"
        )
        self.assertEqual(code, 2)
        self.assertIn("skipped", output)
        self.assertIn(first["slug"], output)

    def test_install_project_scope(self):
        _, skill = self.init_and_distill()
        code, output, _ = self.run_cli(
            "install",
            skill["slug"],
            "--harness",
            "claude",
            "--scope",
            "project",
            "--project-root",
            str(self.project),
        )
        self.assertEqual(code, 0)
        target = self.project / ".claude" / "skills" / skill["slug"] / "SKILL.md"
        self.assertTrue(target.exists())
        self.assertIn("installed", output)

    def test_hooks_dry_run(self):
        code, output, _ = self.run_cli(
            "hooks",
            "install",
            "--harness",
            "claude",
            "--scope",
            "project",
            "--project-root",
            str(self.project),
            "--dry-run",
        )
        self.assertEqual(code, 0)
        self.assertIn("dry-run", output)
        self.assertFalse((self.project / ".claude" / "settings.json").exists())

    def test_hooks_accept_comma_separated_harnesses(self):
        code, output, _ = self.run_cli(
            "hooks",
            "install",
            "--harness",
            "claude,cursor",
            "--scope",
            "project",
            "--project-root",
            str(self.project),
        )
        self.assertEqual(code, 0)
        self.assertTrue((self.project / ".claude" / "settings.json").exists())
        self.assertTrue((self.project / ".cursor" / "hooks.json").exists())
        self.assertIn("claude", output)
        self.assertIn("cursor", output)

    def test_hooks_preserve_existing_settings(self):
        settings = self.project / ".claude" / "settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(
            json.dumps({"hooks": {"UserPromptSubmit": [{"matcher": "", "hooks": [{"type": "command", "command": "echo existing"}]}]}}),
            encoding="utf-8",
        )
        code, _, _ = self.run_cli(
            "hooks", "install", "--harness", "claude", "--scope", "project", "--project-root", str(self.project)
        )
        self.assertEqual(code, 0)
        data = json.loads(settings.read_text(encoding="utf-8"))
        entries = data["hooks"]["UserPromptSubmit"]
        self.assertTrue(any("echo existing" in json.dumps(entry) for entry in entries))
        self.assertTrue(any("t2s suggest" in json.dumps(entry) for entry in entries))
        # Re-running must not duplicate the managed hook.
        self.run_cli(
            "hooks", "install", "--harness", "claude", "--scope", "project", "--project-root", str(self.project)
        )
        data = json.loads(settings.read_text(encoding="utf-8"))
        count = sum(1 for entry in data["hooks"]["UserPromptSubmit"] if "t2s suggest" in json.dumps(entry))
        self.assertEqual(count, 1)

    def test_hook_formats_are_valid_json(self):
        self.init_and_distill()
        for fmt in ("json", "claude", "cursor", "deepseek"):
            code, output, _ = self.run_cli("suggest", "flaky integration tests", "--format", fmt, "--threshold", "0.0")
            self.assertEqual(code, 0)
            parsed = json.loads(output)
            if fmt == "claude" or fmt == "deepseek":
                self.assertIn("hookSpecificOutput", parsed)
            elif fmt == "cursor":
                self.assertTrue(parsed["continue"])
                self.assertIn("user_message", parsed)
                self.assertNotIn("agent_message", parsed)
            else:
                self.assertIn("suggestions", parsed)

    def test_unknown_thread_returns_error(self):
        self.run_cli("init")
        code, output, _ = self.run_cli("distill", "does-not-exist")
        self.assertEqual(code, 1)
        self.assertIn("Unknown thread", output)

    def test_doctor(self):
        self.run_cli("init")
        code, output, _ = self.run_cli("doctor")
        self.assertEqual(code, 0)
        self.assertIn("python", output)
        self.assertIn("workspace", output)


if __name__ == "__main__":
    unittest.main()
