
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from thread_to_skill.store import Store
from thread_to_skill.importer import (
    ImportError,
    import_bundle,
    import_github,
    import_clawhub,
)
from thread_to_skill.publish import PublishError


class ImportTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.skills_dir = self.root / "skills"
        self.store = Store(self.root / "index.db")
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()

        self.metadata = {
            "schema_version": 1,
            "slug": "demo-skill",
            "name": "demo-skill",
            "title": "Demo Skill",
            "description": "A reusable testing procedure.",
            "category": "engineering",
            "tags": ["testing"],
            "version": 1,
            "confidence": 0.8,
        }

        self.body = (
            "---\n"
            'name: "demo-skill"\n'
            'description: "A reusable testing procedure."\n'
            "---\n\n"
            "# Demo Skill\n\n"
            "## When to use\n\n"
            "- When testing software.\n\n"
            "## Procedure\n\n"
            "1. Run the tests.\n"
        )

        self.write_bundle(self.bundle)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def write_bundle(self, path):
        path.mkdir(parents=True, exist_ok=True)

        (path / "SKILL.md").write_text(
            self.body, encoding="utf-8"
        )

        (path / "metadata.json").write_text(
            json.dumps(self.metadata),
            encoding="utf-8",
        )

        (path / "README.md").write_text(
            "# Demo Skill\n",
            encoding="utf-8",
        )

    def test_import_valid_bundle(self):
        skill = import_bundle(
            self.bundle,
            self.skills_dir,
            self.store,
        )

        self.assertEqual(skill.slug, "demo-skill")
        self.assertTrue(
            (Path(skill.path) / "SKILL.md").exists()
        )
        self.assertIsNotNone(
            self.store.get_skill("demo-skill")
        )

    def test_duplicate_skill_rejected(self):
        import_bundle(
            self.bundle,
            self.skills_dir,
            self.store,
        )

        with self.assertRaises(ImportError):
            import_bundle(
                self.bundle,
                self.skills_dir,
                self.store,
            )

        self.assertEqual(self.store.count_skills(), 1)

    def test_missing_skill_file(self):
        (self.bundle / "SKILL.md").unlink()

        with self.assertRaises(ImportError):
            import_bundle(
                self.bundle,
                self.skills_dir,
                self.store,
            )

    def test_invalid_metadata(self):
        (self.bundle / "metadata.json").write_text(
            "invalid json", encoding="utf-8"
        )

        with self.assertRaises(ImportError):
            import_bundle(
                self.bundle,
                self.skills_dir,
                self.store,
            )

    def test_invalid_slug(self):
        self.metadata["slug"] = "../unsafe"
        self.write_bundle(self.bundle)

        with self.assertRaises(ImportError):
            import_bundle(
                self.bundle,
                self.skills_dir,
                self.store,
            )

    def test_sensitive_data_rejected(self):
        self.body += "\nContact: user@example.com\n"
        self.write_bundle(self.bundle)

        with self.assertRaises(PublishError):
            import_bundle(
                self.bundle,
                self.skills_dir,
                self.store,
            )

    def test_source_reference_excluded(self):
        references = self.bundle / "references"
        references.mkdir()

        (references / "thread.md").write_text(
            "Private conversation",
            encoding="utf-8",
        )

        skill = import_bundle(
            self.bundle,
            self.skills_dir,
            self.store,
        )

        self.assertFalse(
            (Path(skill.path) / "references").exists()
        )

    def test_invalid_github_repository(self):
        with self.assertRaises(ImportError):
            import_github(
                "../invalid",
                self.skills_dir,
                self.store,
            )

    @patch("shutil.which", return_value=None)
    def test_missing_github_cli(self, mock_which):
        with self.assertRaises(ImportError):
            import_github(
                "owner/demo-skill",
                self.skills_dir,
                self.store,
            )

    @patch("shutil.which", return_value="gh")
    @patch("subprocess.run")
    def test_github_import(self, mock_run, mock_which):

        def download(command, **kwargs):
            destination = Path(command[4])
            self.write_bundle(destination)

            return Mock(
                returncode=0,
                stdout="success",
                stderr="",
            )

        mock_run.side_effect = download

        skill = import_github(
            "owner/demo-skill",
            self.skills_dir,
            self.store,
        )

        self.assertEqual(skill.slug, "demo-skill")
        self.assertEqual(
            skill.metadata["imported_from"],
            "https://github.com/owner/demo-skill",
        )

    @patch("shutil.which", return_value="gh")
    @patch("subprocess.run")
    def test_github_download_failure(
        self, mock_run, mock_which
    ):
        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="Repository not found",
        )

        with self.assertRaises(ImportError):
            import_github(
                "owner/demo-skill",
                self.skills_dir,
                self.store,
            )

        self.assertEqual(self.store.count_skills(), 0)

    @patch("shutil.which", return_value=None)
    def test_missing_clawhub_cli(self, mock_which):
        with self.assertRaises(ImportError):
            import_clawhub(
                "demo-skill",
                self.skills_dir,
                self.store,
            )

    @patch("shutil.which", return_value="clawhub")
    @patch("subprocess.run")
    def test_clawhub_import(self, mock_run, mock_which):

        def download(command, **kwargs):
            root = Path(kwargs["cwd"])
            destination = root / "skills" / "demo-skill"
            self.write_bundle(destination)

            return Mock(
                returncode=0,
                stdout="success",
                stderr="",
            )

        mock_run.side_effect = download

        skill = import_clawhub(
            "demo-skill",
            self.skills_dir,
            self.store,
        )

        self.assertEqual(skill.slug, "demo-skill")
        self.assertEqual(
            skill.metadata["imported_from"],
            "clawhub:demo-skill",
        )

    @patch("shutil.which", return_value="clawhub")
    @patch("subprocess.run")
    def test_clawhub_download_failure(
        self, mock_run, mock_which
    ):
        mock_run.return_value = Mock(
            returncode=1,
            stdout="",
            stderr="Skill not found",
        )

        with self.assertRaises(ImportError):
            import_clawhub(
                "demo-skill",
                self.skills_dir,
                self.store,
            )

        self.assertEqual(self.store.count_skills(), 0)


if __name__ == "__main__":
    unittest.main()
