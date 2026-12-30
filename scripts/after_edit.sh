#!/usr/bin/env bash
# Claude Code PostToolUse hook. Exit 2 returns the output to the agent.
cd "$(dirname "$0")/.." || exit 2
unset VIRTUAL_ENV
{ uv run ruff check . && uv run mypy .; } >&2 || exit 2
