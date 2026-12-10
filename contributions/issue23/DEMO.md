# EC602 Final Project Demo

## Issue #23: Skill Publishing and Importing

Project: thread-to-skill

Branch: ec602-issue23

## 1. Demo Overview

This demonstration presents the new publishing and

importing functionality implemented for Issue #23.

The demonstration runs locally without publishing

real data or requiring remote authentication.

## 2. Environment Setup

&#x20;   uv sync

## 3. Prepare a Demo Workspace

&#x20;   uv run t2s --home .issue23-demo init

&#x20;   uv run t2s --home .issue23-demo ingest tests/fixtures/slack-export --format slack

&#x20;   uv run t2s --home .issue23-demo distill latest --provider offline --slug issue23-demo

These setup commands are intended for a fresh demo

workspace. If the workspace already exists, reuse

the existing demo skill.

## 4. Display Available Skills

&#x20;   uv run t2s --home .issue23-demo list

Expected result:

The local workspace contains the generated demo skill.

## 5. Demonstrate the Publish Command

&#x20;   uv run t2s publish --help

This displays the available publication options.

## 6. Demonstrate Private Publishing

&#x20;   uv run t2s --home .issue23-demo publish issue23-demo --dry-run --json

Expected result:

- Target: GitHub

- Private: true

- Dry run: true

- No remote repository is created.

The default publication bundle contains:

- README.md

- SKILL.md

- metadata.json

Original conversation reference files are excluded.

## 7. Demonstrate Public Publishing

&#x20;   uv run t2s --home .issue23-demo publish issue23-demo --public --dry-run --json

Expected result:

- Private: false

- Dry run: true

Public publication requires an explicit flag.

## 8. Demonstrate Optional References

&#x20;   uv run t2s --home .issue23-demo publish issue23-demo --include-references --dry-run --json

Expected result:

The publication plan includes the source reference file

if it passes the sensitive information checks.

## 9. Demonstrate ClawHub Support

&#x20;   uv run t2s --home .issue23-demo publish issue23-demo --target clawhub --public --dry-run --json

Expected result:

- Target: ClawHub

- Private: false

- Dry run: true

No actual ClawHub publication occurs.

## 10. Demonstrate Import Support

&#x20;   uv run t2s import --help

The import command supports GitHub and ClawHub.

Remote import behavior is demonstrated through

automated tests using mocked subprocesses.

The local import workflow validates bundles,

sanitizes metadata, rejects duplicates, and

registers skills in the local database.

## 11. Run Automated Tests

&#x20;   uv run python -m unittest discover -s tests -v

Expected result:

&#x20;   Ran 72 tests

&#x20;   OK

Test summary:

- Original tests: 38

- New tests: 34

- Total tests: 72

## 12. Key Takeaways

- CLI-based skill publishing and importing.

- Private-by-default GitHub publication.

- Explicit consent for public publication.

- Network-free dry-run mode.

- Source conversation protection.

- Bundle validation and metadata sanitization.

- Backward compatibility with existing functionality.

## 13. Demo Limitations

Live GitHub and ClawHub operations have not been

verified. Remote operations are tested using mocks.

This demonstration presents an independent

implementation of Issue #23 and does not claim

upstream acceptance or integration.
