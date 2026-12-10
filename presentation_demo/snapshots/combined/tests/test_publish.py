
"""Tests for skill publishing."""

import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from thread_to_skill.publish import (
    PublishError,
    PublishPlan,
    check_sensitive,
    publish_github,
    publish_clawhub,
)


class PublishTests(unittest.TestCase):

    def make_plan(self, private=True):
        return PublishPlan(
            slug="demo-skill",
            target="github",
            repository="skills-demo-skill",
            private=private,
            files={
                "SKILL.md": "# Demo Skill\n",
                "README.md": "# Demo\n",
                "metadata.json": "{}\n",
            },
            warnings=[],
        )

    @patch("shutil.which", return_value="mock-executable")
    @patch("subprocess.run")
    def test_github_private_publish(self, run, which):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="success", stderr=""
        )

        result = publish_github(self.make_plan())

        self.assertEqual(result, "success")
        command = run.call_args_list[-1].args[0]

        self.assertIn("--private", command)
        self.assertNotIn("--public", command)
        self.assertIn("--push", command)
        self.assertIn("skills-demo-skill", command)

    @patch("shutil.which", return_value="mock-executable")
    @patch("subprocess.run")
    def test_github_public_publish(self, run, which):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="success", stderr=""
        )

        publish_github(self.make_plan(private=False))

        command = run.call_args_list[-1].args[0]
        self.assertIn("--public", command)
        self.assertNotIn("--private", command)

    @patch("shutil.which", return_value=None)
    @patch("subprocess.run")
    def test_missing_github_cli(self, run, which):
        with self.assertRaises(PublishError):
            publish_github(self.make_plan())

        run.assert_not_called()

    @patch("shutil.which", return_value="mock-executable")
    @patch("subprocess.run")
    def test_github_auth_failure(self, run, which):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1,
            stdout="", stderr="Not logged in"
        )

        with self.assertRaises(PublishError):
            publish_github(self.make_plan())

        self.assertEqual(run.call_count, 1)

    @patch("shutil.which", return_value="mock-executable")
    @patch("subprocess.run")
    def test_publish_bundle_files(self, run, which):
        plan = self.make_plan()
        observed = []

        def fake_run(command, **kwargs):
            root = Path(kwargs["cwd"])

            if command[:3] == ["gh", "repo", "create"]:
                files = {
                    p.relative_to(root).as_posix()
                    for p in root.rglob("*")
                    if p.is_file()
                }

                self.assertEqual(files, set(plan.files))

                for name, content in plan.files.items():
                    self.assertEqual(
                        (root / name).read_text(
                            encoding="utf-8"
                        ),
                        content,
                    )

                observed.append(root)

            return subprocess.CompletedProcess(
                args=command, returncode=0,
                stdout="success", stderr=""
            )

        run.side_effect = fake_run

        publish_github(plan)

        self.assertEqual(len(observed), 1)
        self.assertFalse(observed[0].exists())

    def test_sensitive_email_rejected(self):
        with self.assertRaises(PublishError):
            check_sensitive(
                "Contact person@example.com",
                "SKILL.md",
            )

    def test_safe_content_accepted(self):
        check_sensitive(
            "Run the integration tests.",
            "SKILL.md",
        )

    def test_publish_plan_metadata(self):
        payload = self.make_plan().to_dict()

        self.assertTrue(payload["private"])
        self.assertEqual(payload["target"], "github")
        self.assertNotIn(
            "references/thread.md",
            payload["files"],
        )







class ClawHubPublishTests(unittest.TestCase):

    def make_plan(self, private=False):
        return PublishPlan(
            slug="demo-skill",
            target="clawhub",
            repository="skills-demo-skill",
            private=private,
            files={
                "SKILL.md": "# Demo Skill\n",
                "README.md": "# Demo\n",
                "metadata.json": "{}\n",
            },
            warnings=[],
        )

    @patch("shutil.which", return_value="clawhub")
    @patch("subprocess.run")
    def test_clawhub_public_publish(self, run, which):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="Published successfully",
            stderr="",
        )

        result = publish_clawhub(self.make_plan())

        self.assertEqual(result, "Published successfully")
        command = run.call_args.args[0]

        self.assertEqual(command[:3], [
            "clawhub", "skill", "publish"
        ])
        self.assertIn("--slug", command)
        self.assertIn("demo-skill", command)

    @patch("subprocess.run")
    def test_clawhub_private_rejected(self, run):
        with self.assertRaises(PublishError):
            publish_clawhub(
                self.make_plan(private=True)
            )

        run.assert_not_called()

    @patch("shutil.which", return_value=None)
    @patch("subprocess.run")
    def test_missing_clawhub_cli(self, run, which):
        with self.assertRaises(PublishError):
            publish_clawhub(self.make_plan())

        run.assert_not_called()

    @patch("shutil.which", return_value="clawhub")
    @patch("subprocess.run")
    def test_clawhub_publish_failure(self, run, which):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1,
            stdout="", stderr="Authentication required",
        )

        with self.assertRaises(PublishError):
            publish_clawhub(self.make_plan())

    @patch("shutil.which", return_value="clawhub")
    @patch("subprocess.run")
    def test_clawhub_timeout(self, run, which):
        run.side_effect = subprocess.TimeoutExpired(
            cmd="clawhub", timeout=120
        )

        with self.assertRaises(PublishError):
            publish_clawhub(self.make_plan())

    @patch("shutil.which", return_value="clawhub")
    @patch("subprocess.run")
    def test_clawhub_bundle_cleanup(self, run, which):
        plan = self.make_plan()
        observed = []

        def fake_run(command, **kwargs):
            root = Path(kwargs["cwd"])

            files = {
                p.relative_to(root).as_posix()
                for p in root.rglob("*")
                if p.is_file()
            }

            self.assertEqual(files, set(plan.files))
            observed.append(root)

            return subprocess.CompletedProcess(
                args=command,
                returncode=0,
                stdout="success",
                stderr="",
            )

        run.side_effect = fake_run

        publish_clawhub(plan)

        self.assertEqual(len(observed), 1)
        self.assertFalse(observed[0].exists())


if __name__ == "__main__":
    unittest.main()
