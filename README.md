# DataWorkbench AI

A local-first desktop IDE for structured data analysis. This is early work: the local engine can import CSV, TSV and Parquet files and read pages of rows. There is no user interface yet.

## Run the engine

You need [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

```bash
DATAWORKBENCH_TOKEN=choose-a-token uv run python -m dataworkbench --workspace ./workspace
```

The engine listens on `127.0.0.1:8765` only. Every request needs the header `Authorization: Bearer <token>`.

| Route | Purpose |
|---|---|
| `GET /health` | Readiness and the workspace identifier |
| `GET /operations` | Available operations and their parameter schemas |
| `POST /operations` | Run an operation |

An operation that fails still returns HTTP 200, with `status` set to `failed` and an error code. Integers beyond JavaScript's safe range, `NaN` and infinity are sent as text; the column's `dtype` gives the real type.

## Develop

See [CLAUDE.md](CLAUDE.md) for the quality gate and [doc/explainer](doc/explainer) for the design.
