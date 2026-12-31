# DataWorkbench AI

A local-first desktop IDE for structured data analysis. This is early work. The desktop app imports CSV, TSV, Parquet and Excel files, shows them in a grid, filters and sorts rows, profiles columns, draws charts, exports data and chart images, and fills blanks, removes duplicates or changes types with a preview and undo. Data and plots each open on their own sheet, saved plots and saved copies of filtered rows are listed on the left, and File opens imports and exports; the Data, Plot and Transform tabs hold the other tools, with settings on the right and results at the bottom. The Settings tab switches between a dark and a light theme. Imports and previews run in the background and can be cancelled. Pipelines and the AI copilot do not exist yet.

## Install

The installers of every released version are on the [releases page](https://github.com/Ishan-Bhattacharya/dataworkbench/releases).

| System | File | To install |
|---|---|---|
| Ubuntu 24.04 or newer (Intel/AMD) | `.deb` | `sudo apt install ./<file>.deb` |
| Windows 10 or 11 (Intel/AMD) | `-setup.exe` | Run it. It installs for your account only. |
| macOS 14 or newer (Apple Silicon) | `.dmg` | Open it and drag the app to Applications. |

The app is not signed with a paid certificate, so Windows and macOS warn you the first time:

- **Windows:** choose **More info**, then **Run anyway**. If Smart App Control is on, Windows 11 blocks unsigned apps and offers no exception for a single app, so this installer cannot be used there.
- **macOS:** try to open the app once, then go to **System Settings > Privacy & Security** and choose **Open Anyway**.

The installed app works offline. On Windows 10 the installer may need the internet once, to add Microsoft's WebView2.

Your datasets and `engine.log` are in one folder. Uninstalling leaves it in place, unless you tick **Delete the application data** in the Windows uninstaller:

| System | Folder |
|---|---|
| Linux | `~/.local/share/ai.dataworkbench.desktop` |
| Windows | `%APPDATA%\ai.dataworkbench.desktop` |
| macOS | `~/Library/Application Support/ai.dataworkbench.desktop` |

## Run the app from source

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

The app starts the engine itself and stops it on exit. `pnpm app` uses the engine in `.venv` and the same datasets as the installed app. After running a newer version from source, an older installed app may no longer open them; update it too.

## Build an installer

```bash
pnpm package deb
```

Use `bash scripts/package_app.sh nsis` on Windows and `pnpm package dmg` on a Mac. Each system builds only its own installer, in `target/release/bundle/`. The **Installers** workflow on GitHub builds, installs and tests all three: start it by hand, or push a tag such as `v0.1.0` to also collect the files in a draft release.

## Run the engine alone

```bash
DATAWORKBENCH_TOKEN=choose-a-token uv run python -m dataworkbench --workspace ./workspace
```

`dataset.list` returns the imported datasets and saved copies. The engine listens on `127.0.0.1:8765` only. Every request needs the header `Authorization: Bearer <token>`.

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
- For numbers: mean, median, sample standard deviation, sum and a 20-bar histogram. Also the 5th, 25th, 75th and 95th percentiles (interpolated), the interquartile range, skewness, excess kurtosis, and how many values are zero, negative or outliers (more than 1.5 interquartile ranges outside the quartiles).
- For text: the shortest, longest and average length in characters, and how many cells are empty or only spaces.
- For dates and times of day on a date: the seconds that pass from the earliest to the latest.
- For true/false: how many are true.

Statistics leave out blank and `NaN` cells. The histogram also leaves out infinity. A statistic that is undefined is missing, and a warning explains why.

### Describe a cell

`dataset.describe_cell` takes a `column`, a `row_id` from a page and the same optional `filters`. It compares the cell with the filled cells of the matching rows:

- For every type except lists and structs: how many cells hold the same value (`equal`, including this one).
- For numbers, dates and times: how many values are lower and higher, and the percentile, which is the share of lower values plus half of the equal ones.
- For numbers: the distance from the mean and the median, the same in standard deviations, and whether it is an outlier by the rule of the column profile.
- For dates: the weekday, the distance from the median, and the previous and next date.
- For text: the length, stray spaces, and values that differ only in case or spaces.
- For a blank cell: how many cells of the column and of the row are blank.

### Describe a range of cells

`dataset.describe_range` takes `columns`, `offset`, `limit` and optional `filters` and `sort`, so the block is the one a page would show. It counts the filled, blank and `NaN` cells. Number columns give a count, sum, average, minimum and maximum; whole and fixed-point numbers are added exactly. Date columns of one type give the earliest and latest.

### Summarise a dataset

`dataset.summarise` takes optional `filters` and runs as a background job. It reports the matching rows, the duplicate rows (only the extra copies), the blank cells and, for each column, the blank cells, distinct values and a `flag`: `blank`, `constant` or `unique`.

### Correlate columns

`dataset.correlate` takes a `method` (`pearson` or `spearman`) and optional `filters`, and runs as a background job. It compares every pair of the first 30 number columns over the rows filled in both. A pair without a `value` has a `reason`: `too_few`, `constant` or `infinite`.

`dataset.run_test` takes a `question` and optional `filters`, and runs as a background job. The `kind` of the question decides its other fields and the tests it allows:

| `kind` | Fields | `test` (default first) |
|---|---|---|
| `one_average` | `column`, `value` | `t`, `wilcoxon` |
| `two_groups` | `column`, `group`, `first`, `second` | `welch`, `student`, `mann_whitney` |
| `many_groups` | `column`, `group` | `welch_anova`, `kruskal` |
| `paired` | `first`, `second` | `t`, `wilcoxon` |
| `two_categories` | `first`, `second` | `chi_square`, `fisher` |
| `two_numbers` | `x`, `y` | `pearson`, `spearman` |

The `finding` holds the estimate with its 95% interval, the effect size, the statistic, the p-value, the groups and the assumption checks. A question the data cannot answer reliably, such as one about a constant column, fails with `test_refused` and the reason.

### Charts and selected rows

- `dataset.chart` takes a `chart` (`kind`, `x`, and where they apply `y`, `measure`, `color`) and optional `filters`.
- `dataset.chart_rows` also takes `sort` and `marks`, each with the `series`, `point` and `x` of a drawn mark. `grid_filters` are the filters of the grid when they differ from those of the chart. It returns `selected_rows`, `hidden_rows` (behind the marks but not in the grid) and `mask`, base64 text with one bit for each row of the grid in display order, lowest bit first.
- `chart.save` stores a chart and its filters under a `name`, `chart.list` takes no dataset and returns the saved charts of all of them, `chart.rename` takes a `chart_id` and a new `name`, and `chart.delete` takes a `chart_id`.

### Export

- `dataset.save_as` copies the rows that match `filters`, in `sort` order, to a new dataset called `name`, and returns its `dataset_id`. The copy has its own versions and row IDs. A name in use, or filters that match nothing, are refused. It runs as a background job.
- `dataset.import` takes a `path`, and for a workbook with several sheets also a `sheet`. `file.list_sheets` takes the `path` of a workbook and returns its `sheets`, each with a `name` and whether it is `hidden`. Excel cells that hold an error or a formula that was never calculated become blank, and a warning names them. Files with a password and the older `.xls` format are refused.
- `dataset.rename` changes the `name`; a name in use is refused. `dataset.delete` deletes a dataset with its versions, saved charts and open preview, and stops the work running on it. This cannot be undone. Copies made from it and imported files stay.
- `dataset.export` writes the rows that match `filters`, in `sort` order, to `path`. The extension sets the format: `.csv`, `.tsv` or `.parquet`. It runs as a background job. CSV and TSV cannot hold lists, structs, durations or binary data, so such columns are refused by name.
- `chart.export_image` writes a PNG or SVG picture, sent as base64 in `image`, to `path`.

Both refuse to replace an existing file unless `replace` is true. Requests whose source is `ai` cannot write files.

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

Imports, exports and cleaning previews run in separate processes, two at a time; others wait. The request returns when its work is done. Meanwhile:

- `job.list` returns every waiting or running job with its `title`, `step`, `seconds` and `fraction`. The fraction is null when progress cannot be measured.
- `job.cancel` takes a `job_id` and stops that job. Its request fails with the code `cancelled`, and its unfinished files are deleted. Requests whose source is `ai` cannot cancel jobs.

Stopping the engine through its managed mode cancels every job.

## Develop

See [CLAUDE.md](CLAUDE.md) for the design and the quality gate.

## Licence

[MIT](LICENSE)

The installers also contain other people's libraries. `THIRD-PARTY-LICENCES.txt`, in the folder where the app is installed, lists each one with its licence and the address of its source code.
