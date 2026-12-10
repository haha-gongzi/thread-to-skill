
"""Prepare skill bundles for publishing to external platforms."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .models import Skill
from .redact import redact_text
from .validate import NAME_RE, validate_skill_dir


class PublishError(ValueError):
    """Raised when a skill cannot be published."""


@dataclass
class PublishPlan:
    slug: str
    target: str
    repository: str
    private: bool
    files: dict[str, str]
    warnings: list[str]

    def to_dict(self) -> dict:
        return {
            "slug": self.slug,
            "target": self.target,
            "repository": self.repository,
            "private": self.private,
            "files": sorted(self.files),
            "warnings": self.warnings,
        }


def check_sensitive(
    text: str,
    filename: str,
    custom_patterns: list[str] | None = None,
) -> None:
    _, report = redact_text(text, custom_patterns)

    if report.total:
        raise PublishError(
            f"Possible sensitive data in {filename}: "
            f"{report.summary()}. Review before publishing."
        )


def prepare_publish(
    skill: Skill,
    *,
    target: str = "github",
    private: bool = True,
    org: str = "",
    repo: str = "",
    include_references: bool = False,
    custom_patterns: list[str] | None = None,
) -> PublishPlan:
    if target not in {"github", "clawhub"}:
        raise PublishError(f"Unknown publish target: {target}")

    if not NAME_RE.fullmatch(skill.slug):
        raise PublishError("Invalid skill slug")

    if target == "clawhub" and private:
        raise PublishError(
            "ClawHub publishing requires explicit public consent."
        )

    source = Path(skill.path)

    if source.is_symlink():
        raise PublishError("Symbolic links cannot be published")

    if not source.is_dir():
        raise PublishError("Skill directory does not exist")

    issues = validate_skill_dir(source)
    errors = [
        issue.message
        for issue in issues
        if issue.level == "error"
    ]

    if errors:
        raise PublishError(
            "Invalid skill: " + "; ".join(errors)
        )

    repository = repo or f"skills-{skill.slug}"

    if not re.fullmatch(r"[A-Za-z0-9_.-]+", repository):
        raise PublishError("Invalid repository name")

    if repository in {".", ".."}:
        raise PublishError("Invalid repository name")

    if org:
        if not re.fullmatch(r"[A-Za-z0-9-]+", org):
            raise PublishError("Invalid organization name")
        repository = f"{org}/{repository}"

    skill_md = source / "SKILL.md"

    if skill_md.is_symlink():
        raise PublishError("Symbolic links cannot be published")

    content = skill_md.read_text(encoding="utf-8")

    warnings = [
        "Review all generated content before publishing. "
        "Automated redaction cannot detect every private detail."
    ]

    if not private:
        warnings.append(
            "Public publishing may expose skill content to anyone."
        )

    if not include_references:
        content = re.sub(
            r"(?m)^  source_threads:.*\n?",
            "",
            content,
        )

        content = re.sub(
            r"(?m)^   \*Evidence:.*\n?",
            "",
            content,
        )

        content = re.split(
            r"(?m)^## Source\s*$",
            content,
            maxsplit=1,
        )[0].rstrip()

        content += "\n"

    metadata = {
        "schema_version": 1,
        "slug": skill.slug,
        "name": skill.name,
        "title": skill.title,
        "description": skill.description,
        "category": skill.category,
        "tags": skill.tags,
        "version": skill.version,
        "confidence": skill.confidence,
    }

    readme = (
        f"# {skill.title}\n\n"
        f"{skill.description}\n\n"
        "## Usage\n\n"
        "See SKILL.md for the reusable procedure.\n\n"
        "Generated with thread-to-skill.\n"
    )

    files = {
        "SKILL.md": content,
        "metadata.json": json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        "README.md": readme,
    }

    if include_references:
        reference = source / "references" / "thread.md"

        if (
            reference.is_symlink()
            or reference.parent.is_symlink()
            or not reference.resolve().is_relative_to(source.resolve())
        ):
            raise PublishError(
                "Symbolic links cannot be published"
            )

        if not reference.is_file():
            raise PublishError("Source reference is missing")

        files["references/thread.md"] = reference.read_text(
            encoding="utf-8"
        )

        warnings.append(
            "WARNING: Source conversation references "
            "will be included in the published bundle."
        )
    else:
        warnings.append(
            "Source conversation references are excluded."
        )

    for filename, text in files.items():
        check_sensitive(text, filename, custom_patterns)

    return PublishPlan(
        slug=skill.slug,
        target=target,
        repository=repository,
        private=private,
        files=files,
        warnings=warnings,
    )

def publish_github(plan: PublishPlan) -> str:
    """Publish a prepared skill bundle using GitHub CLI."""
    import shutil
    import subprocess
    import tempfile

    if plan.target != "github":
        raise PublishError("Expected GitHub publish target")

    if not shutil.which("gh"):
        raise PublishError(
            "GitHub CLI is required. Install gh first."
        )

    if not shutil.which("git"):
        raise PublishError("Git is required")

    def run(command: list[str], cwd: Path) -> str:
        try:
            result = subprocess.run(
                command,
                cwd=cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise PublishError(
                f"{command[0]} command timed out"
            ) from exc
        except OSError as exc:
            raise PublishError(
                f"Unable to execute {command[0]}"
            ) from exc

        if result.returncode != 0:
            raise PublishError(
                f"{command[0]} failed: "
                f"{result.stderr.strip()}"
            )

        return result.stdout.strip()

    with tempfile.TemporaryDirectory(
        prefix="t2s-publish-"
    ) as temp:
        root = Path(temp)

        run(
            ["gh", "auth", "status", "--hostname", "github.com"],
            root,
        )

        for filename, content in plan.files.items():
            destination = root / filename

            if not destination.resolve().is_relative_to(
                root.resolve()
            ):
                raise PublishError("Invalid bundle path")

            destination.parent.mkdir(
                parents=True, exist_ok=True
            )
            destination.write_text(
                content, encoding="utf-8"
            )

        run(["git", "init", "-b", "main"], root)
        run(["git", "add", "--all"], root)
        run(
            ["git", "commit", "-m", "Publish skill bundle"],
            root,
        )

        visibility = (
            "--private" if plan.private else "--public"
        )

        result = run(
            [
                "gh",
                "repo",
                "create",
                plan.repository,
                visibility,
                "--source",
                ".",
                "--remote",
                "origin",
                "--push",
            ],
            root,
        )

        return result

def publish_clawhub(plan: PublishPlan) -> str:
    """Publish a prepared skill bundle using ClawHub CLI."""
    import shutil
    import subprocess
    import tempfile

    if plan.target != "clawhub":
        raise PublishError("Expected ClawHub publish target")

    if plan.private:
        raise PublishError(
            "ClawHub requires explicit public consent."
        )

    executable = shutil.which("clawhub")

    if not executable:
        raise PublishError(
            "ClawHub CLI is required. "
            "Install it with npm install -g clawhub."
        )

    with tempfile.TemporaryDirectory(
        prefix="t2s-clawhub-"
    ) as temp:
        root = Path(temp)

        for filename, content in plan.files.items():
            destination = root / filename

            if not destination.resolve().is_relative_to(
                root.resolve()
            ):
                raise PublishError("Invalid bundle path")

            destination.parent.mkdir(
                parents=True, exist_ok=True
            )
            destination.write_text(
                content, encoding="utf-8"
            )

        command = [
            executable,
            "skill",
            "publish",
            str(root),
            "--slug",
            plan.slug,
            "--name",
            plan.slug,
            "--changelog",
            "Published with thread-to-skill",
        ]

        try:
            result = subprocess.run(
                command,
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise PublishError(
                "ClawHub publishing timed out"
            ) from exc
        except OSError as exc:
            raise PublishError(
                "Unable to execute ClawHub CLI"
            ) from exc

        if result.returncode != 0:
            raise PublishError(
                "ClawHub publishing failed: "
                + result.stderr.strip()
            )

        return result.stdout.strip()
