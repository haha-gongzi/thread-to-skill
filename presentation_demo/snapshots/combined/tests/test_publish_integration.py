
import io
import json
import subprocess
import tempfile
import unittest

from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from thread_to_skill.cli import main
from thread_to_skill.config import Config
from thread_to_skill.store import Store
from thread_to_skill.importer import import_bundle
from thread_to_skill.publish import (
    prepare_publish,
    publish_github,
    PublishError,
)


class PublishIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.config = Config.create(self.root / "workspace")
        self.store = Store(self.config.db_path)

        self.bundle = self.root / "bundle"
        self.bundle.mkdir()

        metadata = {
            "schema_version": 1,
            "slug": "demo-skill",
            "name": "demo-skill",
            "title": "Demo Skill",
            "description": "A reusable testing procedure.",
            "category": "engineering",
            "tags": ["testing"],
            "version": 1,
            "confidence": 0.8,
            "extra_field": "not needed",
        }

        (self.bundle / "metadata.json").write_text(
            json.dumps(metadata), encoding="utf-8"
        )

        (self.bundle / "SKILL.md").write_text(
            "---\n"
            'name: "demo-skill"\n'
            'description: "A reusable testing procedure."\n'
            "---\n\n"
            "# Demo Skill\n\n"
            "## When to use\n\n"
            "- When testing software.\n\n"
            "## Procedure\n\n"
            "1. Run the tests.\n",
            encoding="utf-8",
        )

        self.skill = import_bundle(
            self.bundle,
            self.config.skills_dir,
            self.store,
            origin="integration-test",
        )

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def run_cli(self, *args):
        output = io.StringIO()
        errors = io.StringIO()

        with redirect_stdout(output), redirect_stderr(errors):
            result = main([
                "--home",
                str(self.config.home),
                *args,
            ])

        return result, output.getvalue(), errors.getvalue()

    @patch("subprocess.run")
    def test_dry_run_no_network(self, run):
        result, output, _ = self.run_cli(
            "publish", "demo-skill",
            "--dry-run", "--json",
        )

        self.assertEqual(result, 0)

        data = json.loads(output)
        self.assertTrue(data["dry_run"])
        self.assertTrue(data["private"])

        run.assert_not_called()

    def test_default_bundle_excludes_references(self):
        reference = Path(self.skill.path) / "references"
        reference.mkdir()

        (reference / "thread.md").write_text(
            "Original conversation",
            encoding="utf-8",
        )

        plan = prepare_publish(self.skill)

        self.assertEqual(
            set(plan.files),
            {"SKILL.md", "metadata.json", "README.md"},
        )

        self.assertNotIn(
            "Original conversation",
            "".join(plan.files.values()),
        )

    def test_import_metadata_sanitized(self):
        metadata = json.loads(
            (Path(self.skill.path) / "metadata.json")
            .read_text(encoding="utf-8")
        )

        self.assertNotIn("extra_field", metadata)

        self.assertEqual(
            metadata["imported_from"],
            "integration-test",
        )

    @patch("shutil.which", return_value="gh")
    @patch("subprocess.run")
    def test_github_timeout(self, run, which):
        run.side_effect = subprocess.TimeoutExpired(
            cmd="gh", timeout=120
        )

        plan = prepare_publish(self.skill)

        with self.assertRaises(PublishError):
            publish_github(plan)

    @patch("thread_to_skill.cli.publish_github")
    def test_publish_json_output(self, publish):
        publish.return_value = "Mock publish successful"

        result, output, errors = self.run_cli(
            "publish", "demo-skill", "--json"
        )

        self.assertEqual(result, 0)

        data = json.loads(output)
        self.assertFalse(data["dry_run"])

        self.assertEqual(
            data["result"],
            "Mock publish successful",
        )

        self.assertIn("Note:", errors)

    @patch("thread_to_skill.cli.import_github")
    def test_import_cli_dispatch(self, importer):
        importer.return_value = self.skill

        result, output, _ = self.run_cli(
            "import", "owner/demo-skill",
            "--target", "github", "--json",
        )

        self.assertEqual(result, 0)
        self.assertEqual(
            json.loads(output)["slug"],
            "demo-skill",
        )

        importer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
