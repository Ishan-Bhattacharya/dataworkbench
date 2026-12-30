# DataWorkbench AI

A local-first desktop IDE for structured data analysis. This is early work. The desktop app imports CSV, TSV and Parquet files, shows them in a grid, filters and sorts rows, profiles columns, draws charts, and fills blanks, removes duplicates or changes types with a preview and undo. Imports and previews run in the background and can be cancelled. Pipelines, the AI copilot and an installer do not exist yet.

## Run the app

You need [uv](https://docs.astral.sh/uv/), Node 24, pnpm 10, Rust and the [Tauri system libraries](https://v2.tauri.app/start/prerequisites/).

```bash
uv sync
```

```bash
pnpm install
```

```bash
pnpm app
```

The app starts the engine itself and stops it on exit. It only runs from this folder, because it uses the engine in `.venv`. On Linux your datasets and `engine.log` are in `~/.local/share/ai.dataworkbench.desktop`.

## Run the engine alone

```bash
DATAWORKBENCH_TOKEN=choose-a-token uv run python -m dataworkbench --workspace ./workspace
```

`dataset.list` returns the imported datasets. The engine listens on `127.0.0.1:8765` only. Every request needs the header `Authorization: Bearer <token>`.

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

### Clean data

| Operation | Parameters |
|---|---|
| `clean.fill_blanks` | `column`, `method` (`value`, `mean`, `median`, `most_common`, `previous`, `next`), `value` |
| `clean.remove_duplicates` | `columns` (all by default), `keep` (`first` or `last`) |
| `clean.change_type` | `column`, `target` (`integer`, `number`, `text`, `boolean`, `date`, `datetime`), `date_format`, `on_error` (`stop` or `blank`) |

A change takes two requests:

1. Send it with `"execution_mode": "preview"`. The result has a `preview_id`, warnings, counts and up to ten affected rows before and after. The dataset does not change.
2. Send the same request with `"execution_mode": "commit"` and the `preview_id`. The previewed output becomes the next version. Use `"discard"` to drop it instead.

A commit fails if the dataset changed after the preview. Each dataset has one open preview, and previews do not survive a restart.

`dataset.undo` and `dataset.redo` move between versions, and `dataset.history` lists them. No version is deleted, so each one uses disk space. Requests whose source is `ai` can preview but not commit, undo or redo.

### Background jobs

Imports and cleaning previews run in separate processes, two at a time; others wait. The request returns when its work is done. Meanwhile:

- `job.list` returns every waiting or running job with its `title`, `step`, `seconds` and `fraction`. The fraction is null when progress cannot be measured.
- `job.cancel` takes a `job_id` and stops that job. Its request fails with the code `cancelled`, and its unfinished files are deleted. Requests whose source is `ai` cannot cancel jobs.

Stopping the engine through its managed mode cancels every job.

## Develop

See [CLAUDE.md](CLAUDE.md) for the quality gate and [doc/explainer](doc/explainer) for the design.
