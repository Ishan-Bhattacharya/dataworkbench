# DataWorkbench AI

A local-first desktop IDE for structured data analysis. This is early work: the local engine can import CSV, TSV and Parquet files and read filtered, sorted pages of rows and profile columns. There is no user interface yet.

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

### Filter and sort

`dataset.read_page` accepts `filters` and `sort`. Neither changes the dataset.

```json
{
  "filters": [
    {"column": "price", "operator": "ge", "value": 100},
    {"column": "region", "operator": "contains", "value": "east"}
  ],
  "sort": [{"column": "price", "descending": true}],
  "offset": 0,
  "limit": 100
}
```

- Operators: `eq`, `ne`, `lt`, `le`, `gt`, `ge`, `in` (takes `values`), `contains`, `starts_with`, `ends_with`, `is_null`, `is_not_null`.
- A row must match every filter. Text searches ignore case unless `case_sensitive` is true.
- Blank cells match `ne`, but no other comparison.
- Blank and `NaN` cells sort last in both directions. Ties keep file order.
- `matching_rows` in the result counts the rows that pass the filters.

### Profile a column

`dataset.profile_column` takes a `column` and the same optional `filters`. It reports:

- For every type: how many cells are filled, blank and `NaN`.
- Except for lists and structs: distinct values, minimum, maximum and the ten most common values.
- For numbers: mean, median, sample standard deviation, sum and a 20-bar histogram.

Statistics leave out blank and `NaN` cells. The histogram also leaves out infinity.

## Develop

See [CLAUDE.md](CLAUDE.md) for the quality gate and [doc/explainer](doc/explainer) for the design.
