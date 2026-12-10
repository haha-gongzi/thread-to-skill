#!/usr/bin/env python3
"""Replay Issue #23 acceptance examples without contacting a remote service.

Use a fresh process for each source snapshot. The after case mocks only the
GitHub clone transport; bundle creation, CLI dispatch, import validation,
file writes, database registration, and duplicate rejection are real.
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch


def require(condition: bool, message: str) -> None:
    """Keep acceptance checks active even if Python runs with -O."""
    if not condition:
        raise AssertionError(message)


def run_cli(main, *arguments: str) -> tuple[int, str, str]:
    """Capture the real public CLI while retaining its actual exit status."""
    output = io.StringIO()
    errors = io.StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        try:
            status = main(list(arguments))
        except SystemExit as exc:
            status = int(exc.code or 0)
    return status, output.getvalue(), errors.getvalue()


def require_success(result: tuple[int, str, str]) -> str:
    status, output, errors = result
    require(status == 0, f"CLI exit {status}: {output}\n{errors}")
    return output


def demonstrate_before(main) -> None:
    """Show the actual baseline's missing commands, not an import error."""
    print("ISSUE #23 - BEFORE: original command interface")
    commands = (
        ("publish", "issue23-demo", "--dry-run", "--json"),
        ("import", "https://github.com/example/skills-issue23-demo", "--json"),
    )
    with patch("subprocess.run", side_effect=AssertionError("Unexpected process")), \
         patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")):
        for command in commands:
            code, output, errors = run_cli(main, *command)
            require(code == 2, f"Expected unsupported command: {output} {errors}")
            relevant = next(
                (line for line in errors.splitlines() if "invalid choice:" in line),
                "",
            )
            require(command[0] in relevant, f"Wrong rejection: {errors}")
            # Keep the actual error, omitting the long list of other commands.
            error = relevant.split(" (choose from", 1)[0]
            print(f"  t2s {command[0]} ... -> exit={code}; {error}")
    print("PASS: both requested commands are unavailable in this baseline.")


def demonstrate_after(main, repo: Path) -> None:
    from thread_to_skill.config import Config
    from thread_to_skill.publish import prepare_publish
    from thread_to_skill.store import Store
    from thread_to_skill.validate import validate_skill_dir

    print("ISSUE #23 - AFTER: real local behavior; GitHub download mocked")
    fixture = repo / "tests" / "fixtures" / "slack-export"
    require(fixture.is_dir(), f"Missing synthetic fixture: {fixture}")
    slug = "issue23-demo"
    with tempfile.TemporaryDirectory(prefix="ec602-publish-case-") as temporary:
        root = Path(temporary)
        source_home = root / "source-workspace"
        target_home = root / "target-workspace"
        with patch("subprocess.run", side_effect=AssertionError("Unexpected process")) as process, \
             patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")) as network:
            for home in (source_home, target_home):
                require_success(run_cli(main, "--home", str(home), "init", "--provider", "offline"))
            require_success(run_cli(
                main, "--home", str(source_home), "ingest", str(fixture),
                "--format", "slack",
            ))
            require_success(run_cli(
                main, "--home", str(source_home), "distill", "latest",
                "--provider", "offline", "--slug", slug,
            ))
            publish_arguments = (
                "--home", str(source_home), "publish", slug,
                "--dry-run", "--json",
            )
            private = json.loads(require_success(run_cli(main, *publish_arguments)))
            public = json.loads(require_success(run_cli(main, *publish_arguments, "--public")))
            references = json.loads(require_success(run_cli(
                main, *publish_arguments, "--include-references",
            )))
            require(private["private"] is True and private["dry_run"] is True,
                    "Private dry-run contract failed")
            require(public["private"] is False, "Explicit public choice failed")
            require(set(private["files"]) == {"SKILL.md", "metadata.json", "README.md"},
                    "Unexpected default bundle files")
            require("references/thread.md" in references["files"],
                    "Reference opt-in failed")
            require(any("WARNING" in item for item in references["warnings"]),
                    "Missing warning for reference inclusion")
            process.assert_not_called()
            network.assert_not_called()
            print(f"  private={str(private['private']).lower()}; dry_run={str(private['dry_run']).lower()}")
            print("  files=" + ", ".join(private["files"]))
            print("  references excluded by default; opt-in includes them with a warning")
            print(f"  explicit --public -> private={str(public['private']).lower()}; external calls=0")

        source_config = Config.load(source_home)
        source_store = Store(source_config.db_path)
        try:
            skill = source_store.get_skill(slug)
            require(skill is not None, "Generated skill was not indexed")
            plan = prepare_publish(skill)
        finally:
            source_store.close()
        bundle = root / "prepared-bundle"
        bundle.mkdir()
        for name, content in plan.files.items():
            destination = bundle / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")

        def fixture_clone(command, **kwargs):
            require(command[1:3] == ["repo", "clone"],
                    f"Unexpected external operation: {command}")
            require(command[3] == "example/skills-issue23-demo",
                    "Wrong requested repository")
            require(command[5:] == ["--", "--depth", "1", "--no-recurse-submodules"],
                    "Unexpected clone options")
            shutil.copytree(bundle, Path(command[4]))
            return subprocess.CompletedProcess(command, 0, "", "")

        import_arguments = (
            "--home", str(target_home), "import",
            "https://github.com/example/skills-issue23-demo", "--json",
        )
        with patch("shutil.which", return_value="fixture-gh"), \
             patch("subprocess.run", side_effect=fixture_clone) as download, \
             patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")) as network:
            imported = json.loads(require_success(run_cli(main, *import_arguments)))
            first_clone_calls = download.call_count
            duplicate_status, duplicate_output, duplicate_errors = run_cli(main, *import_arguments)
            require(first_clone_calls == 1 and download.call_count == 2,
                    "The real import path did not invoke the expected mocked transport")
            network.assert_not_called()
        require(imported["slug"] == slug and imported["status"] == "active",
                "Imported skill is not active")
        require(duplicate_status == 1 and "already exists" in duplicate_output,
                f"Duplicate was not rejected: {duplicate_output} {duplicate_errors}")

        target_config = Config.load(target_home)
        target_store = Store(target_config.db_path)
        try:
            stored = target_store.get_skill(slug)
            require(stored is not None and stored.source_threads == [],
                    "Imported provenance/index contract failed")
            stats = target_store.stats()
            timeline = target_store.stats_timeline()
            ingested = sum(week["ingested"] for week in timeline.values())
            distilled = sum(week["distilled"] for week in timeline.values())
            require(stats["skills"] == 1 and stats["threads"] == 0,
                    "Unexpected imported workspace totals")
            require(ingested == 0 and distilled == 0,
                    "Import must not fabricate ingestion or distillation events")
            issues = validate_skill_dir(Path(stored.path))
            errors = [issue for issue in issues if issue.level == "error"]
            require(not errors, f"Imported skill validation failed: {errors}")
            require((Path(stored.path) / "SKILL.md").read_text(encoding="utf-8") == plan.files["SKILL.md"],
                    "Import changed the prepared skill body")
            warnings = [issue.message for issue in issues if issue.level == "warning"]
            require(any("references/thread.md is missing" in text for text in warnings),
                    "Expected missing-reference warning was absent")
            print(f"  import -> slug={imported['slug']}; status={imported['status']}; errors={len(errors)}")
            print("  warning: references/thread.md is missing (intentionally excluded)")
            print(f"  duplicate import -> exit={duplicate_status}; original skill unchanged")
            print(f"  imported workspace -> threads={stats['threads']}; skills={stats['skills']}; ingested={ingested}; distilled={distilled}")
        finally:
            target_store.close()
    print("PASS: private preview, opt-in references, local import, duplicate rejection.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--case", choices=("before", "after"), default="after")
    options = parser.parse_args()
    repo = options.repo.expanduser().resolve()
    package_root = repo / "src"
    require((package_root / "thread_to_skill" / "cli.py").is_file(),
            f"Not a thread-to-skill source snapshot: {repo}")
    sys.path.insert(0, str(package_root))
    import thread_to_skill.cli as cli
    require(Path(cli.__file__).resolve().is_relative_to(package_root),
            "Imported the wrong source snapshot")
    if options.case == "before":
        demonstrate_before(cli.main)
    else:
        demonstrate_after(cli.main, repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
