#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

MSYS_NO_PATHCONV=1 PYTHONPATH=. uv run pyinstaller --noconfirm --clean --log-level WARN --name engine \
  --paths . --distpath target --workpath target/pyinstaller --specpath target/pyinstaller \
  --collect-submodules dataworkbench \
  --add-data "../../dataworkbench/migrations:dataworkbench/migrations" \
  --collect-all tzdata \
  --exclude-module mypy --exclude-module hypothesis --exclude-module pytest \
  --exclude-module _pytest --exclude-module setuptools \
  scripts/engine_entry.py
