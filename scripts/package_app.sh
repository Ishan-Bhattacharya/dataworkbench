#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

scripts/package_engine.sh

mkdir -p target/third_party
pnpm licenses list --prod --json > target/third_party/interface.json
cargo metadata --format-version 1 --locked \
  --filter-platform "$(rustc -vV | sed -n 's/^host: //p')" > target/third_party/shell.json
uv run python -m scripts.third_party

pnpm tauri build --ci --bundles "$1" --config src-tauri/tauri.bundle.conf.json
