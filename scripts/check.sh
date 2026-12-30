#!/usr/bin/env bash
# Run every quality gate. Any warning or error fails the run.
set -euo pipefail
cd "$(dirname "$0")/.."

run() {
  echo "== $*"
  "$@"
}

run uv run ruff check --no-fix --ignore-noqa .
run uv run pyright --warnings
run uv run mypy .
run uv run pytest
run uv run python scripts/check_syntax.py .
run pnpm run lint
if [[ -n "$(find . -name '*.ts*' -not -path '*/node_modules/*' -not -path './databench-dev/*' -not -path './.venv/*')" ]]; then
  run pnpm run typecheck
  run pnpm run format
  run pnpm run test
  run pnpm run build
fi
run pnpm run duplicates
if [[ -f Cargo.toml ]]; then
  run cargo fmt --all --check
  run cargo clippy --workspace --all-targets -- -D warnings -D clippy::excessive_nesting \
    -D clippy::todo -D clippy::unimplemented
  run cargo test --workspace
fi
echo "All gates passed."
