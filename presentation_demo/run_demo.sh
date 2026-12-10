#!/usr/bin/env bash
# Use an existing course interpreter. Never install or download at show time.
set -euo pipefail
demo_root="$(cd "$(dirname "$0")" && pwd)"
cd "$demo_root"

supports_project() {
  "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

if [[ -n "${EC602_DEMO_PYTHON:-}" ]]; then
  if supports_project "$EC602_DEMO_PYTHON"; then
    exec "$EC602_DEMO_PYTHON" "$demo_root/demo.py" "$@"
  fi
  echo 'EC602_DEMO_PYTHON must name a working Python 3.10+ interpreter.' >&2
  exit 2
fi

course_python="${EC602_FINAL_REPO:-$demo_root/..}/.venv/bin/python"
if [[ -x "$course_python" ]] && supports_project "$course_python"; then
  exec "$course_python" "$demo_root/demo.py" "$@"
fi

for candidate in python3.14 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 && supports_project "$candidate"; then
    exec "$candidate" "$demo_root/demo.py" "$@"
  fi
done

if command -v uv >/dev/null 2>&1; then
  exec uv run --offline --no-project --python 3.14 python "$demo_root/demo.py" "$@"
fi

echo 'No existing Python 3.10+ found. Set EC602_DEMO_PYTHON to your course Python.' >&2
exit 2
