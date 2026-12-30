#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHONPATH=. uv run pyinstaller --noconfirm --clean --log-level WARN --name engine \
  --paths . --distpath target --workpath target/pyinstaller --specpath target/pyinstaller \
  --collect-submodules dataworkbench \
  --add-data "$PWD/dataworkbench/migrations:dataworkbench/migrations" \
  scripts/engine_entry.py
