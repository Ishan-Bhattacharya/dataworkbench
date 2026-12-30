#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

scripts/package_engine.sh
pnpm tauri build --ci --bundles "$1" --config src-tauri/tauri.bundle.conf.json
