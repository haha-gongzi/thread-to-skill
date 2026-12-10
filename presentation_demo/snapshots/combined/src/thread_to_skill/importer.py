
"""Import published skill bundles into a local workspace."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from .models import Skill
from .store import Store
from .util import now_iso
from .validate import NAME_RE, validate_skill_dir
from .publish import check_sensitive


class ImportError(ValueError):
    """Raised when a skill cannot be imported."""


def import_bundle(
    source: Path,
    skills_dir: Path,
    store: Store,
    *,
    origin: str = "",
) -> Skill:
    source = Path(source)
    skills_dir = Path(skills_dir)

    if source.is_symlink():
        raise ImportError("Symbolic links are not allowed")

    if not source.is_dir():
        raise ImportError("Skill bundle does not exist")

    files = {}

    for filename in (
        "SKILL.md",
        "metadata.json",
        "README.md",
    ):
        path = source / filename

        if path.is_symlink():
            raise ImportError("Symbolic links are not allowed")

        if not path.is_file():
            if filename == "README.md":
                continue
            raise ImportError(f"Missing {filename}")

        if path.stat().st_size > 2_000_000:
            raise ImportError(f"File too large: {filename}")

        text = path.read_text(encoding="utf-8")
        check_sensitive(text, filename)
        files[filename] = text

    try:
        metadata = json.loads(files["metadata.json"])
    except ValueError as exc:
        raise ImportError("Invalid metadata.json") from exc

    if not isinstance(metadata, dict):
        raise ImportError("Metadata must be a JSON object")

    slug = metadata.get("slug", "")

    if not isinstance(slug, str) or not NAME_RE.fullmatch(slug):
        raise ImportError("Invalid skill slug")

    destination = skills_dir / slug

    if store.get_skill(slug) or destination.exists() or destination.is_symlink():
        raise ImportError(f"Skill already exists: {slug}")

    description = metadata.get("description", "")
    title = metadata.get("title", slug)
    category = metadata.get("category", "uncategorized")
    tags = metadata.get("tags", [])

    if not isinstance(description, str) or not description.strip():
        raise ImportError("Missing skill description")

    if not isinstance(title, str) or not isinstance(category, str):
        raise ImportError("Invalid skill metadata")

    if not isinstance(tags, list) or not all(
        isinstance(tag, str) for tag in tags
    ):
        raise ImportError("Invalid skill tags")

    try:
        version = int(metadata.get("version", 1))
        confidence = float(metadata.get("confidence", 0.5))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ImportError("Invalid version or confidence") from exc

    if version < 1 or not 0 <= confidence <= 1:
        raise ImportError("Invalid version or confidence")

    timestamp = now_iso()

    local_metadata = {
        "schema_version": 1,
        "slug": slug,
        "name": slug,
        "title": title,
        "description": description,
        "category": category,
        "tags": tags,
        "version": version,
        "confidence": confidence,
        "imported_from": origin,
    }

    files["metadata.json"] = json.dumps(
        local_metadata,
        ensure_ascii=False,
        indent=2,
    ) + "\n"

    skill = Skill(
        slug=slug,
        name=slug,
        title=title,
        description=description,
        summary=description,
        category=category,
        tags=tags,
        triggers=[],
        version=version,
        confidence=confidence,
        status="active",
        path=str(destination.resolve()),
        source_threads=[],
        created_at=timestamp,
        updated_at=timestamp,
        body=files["SKILL.md"],
        metadata=local_metadata,
    )

    skills_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(
        prefix="t2s-import-",
        dir=skills_dir,
    ) as temp:
        staged = Path(temp) / slug
        staged.mkdir()

        for filename, content in files.items():
            (staged / filename).write_text(
                content, encoding="utf-8"
            )

        issues = validate_skill_dir(staged)

        errors = [
            issue.message
            for issue in issues
            if issue.level == "error"
        ]

        if errors:
            raise ImportError(
                "Invalid skill: " + "; ".join(errors)
            )

        destination.mkdir(exist_ok=False)

        try:
            for path in staged.iterdir():
                shutil.copy2(path, destination / path.name)

            store.save_skill(skill)

        except Exception:
            store.conn.rollback()
            shutil.rmtree(destination)
            raise

    return skill

def import_github(
    repository: str,
    skills_dir: Path,
    store: Store,
) -> Skill:
    """Download a GitHub skill bundle and import it."""

    import re
    import subprocess

    repository = repository.strip()

    prefix = "https://github.com/"

    if repository.startswith(prefix):
        repository = repository[len(prefix):]

    repository = repository.rstrip("/")

    if repository.endswith(".git"):
        repository = repository[:-4]

    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+",
        repository,
    ):
        raise ImportError("Invalid GitHub repository")

    if repository.split("/")[-1] in {".", ".."}:
        raise ImportError("Invalid repository name")

    executable = shutil.which("gh")

    if not executable:
        raise ImportError(
            "GitHub CLI is required. Install gh first."
        )

    with tempfile.TemporaryDirectory(
        prefix="t2s-github-import-"
    ) as temp:
        root = Path(temp)
        bundle = root / "bundle"

        command = [
            executable,
            "repo",
            "clone",
            repository,
            str(bundle),
            "--",
            "--depth",
            "1",
            "--no-recurse-submodules",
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
            raise ImportError(
                "GitHub download timed out"
            ) from exc

        except OSError as exc:
            raise ImportError(
                "Unable to execute GitHub CLI"
            ) from exc

        if result.returncode != 0:
            raise ImportError(
                "GitHub download failed: "
                + result.stderr.strip()
            )

        return import_bundle(
            bundle,
            skills_dir,
            store,
            origin=f"https://github.com/{repository}",
        )

def import_clawhub(
    slug: str,
    skills_dir: Path,
    store: Store,
) -> Skill:
    """Download a ClawHub skill and import it."""

    import re
    import subprocess

    slug = slug.strip()

    if not re.fullmatch(
        r"(?:@[A-Za-z0-9][A-Za-z0-9-]*/)?"
        r"[a-z0-9]+(?:-[a-z0-9]+)*",
        slug,
    ):
        raise ImportError("Invalid ClawHub skill slug")

    executable = shutil.which("clawhub")

    if not executable:
        raise ImportError(
            "ClawHub CLI is required. "
            "Install it with npm install -g clawhub."
        )

    with tempfile.TemporaryDirectory(
        prefix="t2s-clawhub-import-"
    ) as temp:
        root = Path(temp)

        command = [
            executable,
            "--workdir",
            str(root),
            "--dir",
            "skills",
            "--no-input",
            "install",
            slug,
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
            raise ImportError(
                "ClawHub download timed out"
            ) from exc

        except OSError as exc:
            raise ImportError(
                "Unable to execute ClawHub CLI"
            ) from exc

        if result.returncode != 0:
            raise ImportError(
                "ClawHub download failed: "
                + result.stderr.strip()
            )

        bundle = root / "skills" / slug.split("/")[-1]

        if bundle.is_symlink() or not bundle.resolve().is_relative_to(
            root.resolve()
        ):
            raise ImportError("Unsafe downloaded bundle path")

        if not bundle.is_dir():
            raise ImportError(
                "Downloaded skill directory not found"
            )

        return import_bundle(
            bundle,
            skills_dir,
            store,
            origin=f"clawhub:{slug}",
        )
