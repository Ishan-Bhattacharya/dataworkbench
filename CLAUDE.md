# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Status: engine and first screen

`dataworkbench/` is the Python sidecar. It imports CSV, TSV, Parquet and Excel files and serves filtered, sorted pages of rows, column profiles, cell statistics, dataset summaries, correlations, hypothesis tests and charts. Cleaning operations change a dataset through preview, commit and undo. `src-tauri/` is the Rust shell and `src/` the React interface: import, grid, filter, sort, column profile, cell statistics, dataset summary, correlation heatmap, hypothesis tests, charts that can be saved, exported as images and used to select rows, sheets of data and plots that can be reordered and come back after a restart, renaming and deleting data, data export, saving filtered rows as a separate dataset, cleaning with undo, editing single cells, and a dark or light theme. Imports, exports, saved copies, cleaning previews, dataset summaries, correlations and hypothesis tests run as background jobs that can be cancelled. Installers for Linux, Windows and Mac are built by GitHub Actions. There are no pipelines or AI code yet.

```bash
pnpm app
```

```bash
pnpm test
```

`pnpm app` opens the desktop window. `pnpm test` runs the interface tests; `cargo test` runs the shell tests against the real engine.

```bash
DATAWORKBENCH_TOKEN=choose-a-token uv run python -m dataworkbench --workspace ./workspace
```

```bash
uv run pytest
```

```bash
uv run pytest tests/test_read_page.py --no-cov
```

These start the engine alone on `127.0.0.1:8765`, run every Python test (failing under 90% coverage) and run one file.

Page reads order row IDs first and then fetch only the visible rows (`view.py`, `operations/read_page.py`); sorting whole rows takes over a second per page at 1M rows. Refer to columns with `cs.by_name`, not `pl.col`, which treats names such as `*` as patterns.

Operations that change data are defined with `modification()` (`changes.py`) from a function that returns a `Change`; it supplies preview, commit and discard. The Interconnect refuses a commit, undo, redo, cancel or file write whose source is not `gui`. A conversion or fill must never round or drop a value without an error or a warning. `clean.edit_cell` is the exception to showing a preview: the interface commits it straight away (`grid/useEdit.ts`), and it refuses a value it cannot store as typed.

Heavy work goes through `context.jobs.run()` (`jobs.py`), which runs it in a worker process, two at a time, and kills the process to cancel. The work must be a module-level function (or a `partial` of one) that only writes staged files; publishing files and writing metadata stay in the engine process, so a killed worker cannot damage a dataset. Report a fraction only when it is really known. A cancelled request fails with `cancelled`, which the interface does not show as an error. In `src/`, give a mutation that runs a job `mutationKey: JOB_KEY`, or the job strip will not poll for it; start the `queryKey` of a query that runs a job with `JOB_KEY` for the same reason, and run it through `runWhileWanted` (`engine/queries.ts`), which cancels the job once nobody shows its result.

`dataworkbench/inference/` holds the hypothesis tests; `dataset.run_test` is their one operation. Only a worker may import SciPy, because loading it takes about 1.75 s: `run_test.py` imports only `inference/questions.py` and `inference/results.py`, and its worker function loads the rest. Refuse a doubtful result with `refuse()` and a reason; never return it or switch tests silently. Move numbers to a shared scale with `samples.py` before Float64, or large close integers lose their differences. Take ranks from `Sample.order` and row-by-row differences from `ranks.py`, never from the scaled values, which blur when one value is far from the rest. The interface only writes the sentence (`src/inference/sentence.ts`), which never says "proves" or "no difference".

`excel.py` reads a sheet with `fastexcel`, which turns error cells and formulas without a saved result into blanks, and true or false beside numbers into 1 or 0, without saying so. `inspect_sheet` therefore looks through the stored cells first; every loss it finds must become a warning. It cannot read the older `.xls` and `.xlsb` formats, so those are refused. `file.list_sheets` lists the sheets for the chooser, and each chosen sheet is a separate `dataset.import`.

Operations that write a file for the user take a `Destination` and write through `written()` (`files.py`), which replaces the target only when the file is complete. An existing file is replaced only with `replace: true`, which `saveFile.ts` sends only when the save dialog itself asked about that exact name.

`dataset.save_as` makes a new dataset with its own row IDs and records its origin (`dataset_origin`). A name typed by the user must be new; imports may repeat one, so the database has no unique constraint and `add_copy` checks after its first write.

`dataset.delete` removes the metadata first and the files last, so a failure can only leave unused files. A new table with a `dataset_id` must be added to `delete_dataset` (`metadata.py`), or its foreign key blocks deleting.

`dataset.chart_rows` recalculates the chart to find the rows behind chosen marks and fails with `chart_changed` if they no longer match. The grid scrolls with `nextScroll` (`grid/scroll.ts`), not Glide's `scrollTo`, which misses the row in grids taller than the browser's 33.5 million pixel limit (about 987,000 rows).

`scripts/package_engine.sh` turns the engine into `target/engine` with PyInstaller, and `scripts/package_app.sh <deb|nsis|dmg>` puts it in an installer. PyInstaller cannot see a module loaded by name, so everything under `dataworkbench` is collected; a library loaded by name must be added there. `tests/test_packaged_engine.py` runs the engine as a separate program, from source by default or the one named by `DATAWORKBENCH_ENGINE`; extend it when an operation uses a new library. `.github/workflows/installers.yml` runs on tags `v*` (draft release) and `try-<linux|windows|mac>-<n>` (test build).

`scripts/third_party.py` writes `THIRD-PARTY-LICENCES.txt` for the installer from what PyInstaller packed and what `pnpm` and `cargo` list; it stops the build if a library has no licence text. A library that no tool lists, because it is compiled into Python or Rust or added by Tauri's packager, goes in `scripts/licence_texts/built_in.toml`, and a missing standard text beside it.

Two Windows traps in the engine: workers must not inherit the pipe that `private_input()` (`__main__.py`) reads, or SciPy never finishes loading in them; and a worker killed while starting leaves its pipe open, so `jobs.py` also waits for the process itself.

To add an operation, create a module in `dataworkbench/operations/` with a parameter model, a handler and an `OperationDefinition`, and list it in `operations/__init__.py`. To change a metadata table, edit `tables.py` and add a revision in `migrations/versions/`; a test fails if they differ.

The WebView has one Tauri command, `submit` (`src-tauri/src/main.rs`). The shell adds the token, workspace and `source: "gui"`, so the page never sees the token and cannot claim another source. A development build starts the engine from this source tree's `.venv`, a release build starts the packaged one from its resource folder (`engine.rs`), both with `--managed`: the engine prints its port and stops when its standard input closes.

In `src/`, call the engine only through `run()` (`engine/client.ts`) and the hooks in `engine/queries.ts`; `workspace/store.ts` holds what is selected. Its top level is the open sheet; the other sheets wait in `parked` (`workspace/sheets.ts`), so read and set the open sheet directly, but after an `await` use `change(id, …)` with the sheet that started the work. Keep what is typed in a right bar form in the sheet's `draft` (`workspace/useDraft.ts`), or looking at another sheet loses it. In the store, `tool` decides what the right bar shows (`workspace/Inspector.tsx`) and `result` what the bottom panel shows (`workspace/BottomPanel.tsx`). `workspace/tools.ts` lists every ribbon tool; add a new tool there and in `Inspector.tsx`. `DataGrid` writes its scroll position and column widths to the sheet only when it is removed, because every store change redraws the window. Open sheets are kept in `localStorage` by `workspace/savedSheets.ts` and restored when the first dataset list arrives; raise `FORMAT` there when the shape of a kept field changes, or an old one is restored as it is. Hiding the ribbon or the bottom panel must not rebuild the grid, or its selection and scroll position are lost. The selected cell or range is a position (`cell` in the sheet), not a row, so the Cell tool always describes what is highlighted after sorting or filtering. Rows load in blocks of 200 as they scroll into view. Never round a whole number on screen (`format.ts`). The engine calculates every chart (`operations/chart.py`) and reports each limit as a warning; `chart/figure.ts` only draws. Plotly's toolbar is an explicit list in `chart/Plot.tsx` because its default one uploads charts to Plotly's cloud, and Plotly reads labels as HTML, so escape data. React stays on 18 because Glide Data Grid does not support 19. Plotly also sends `plotly_selected` after a redraw; only events with `range` or `lassoPoints` come from the user (`chart/Plot.tsx`). Every colour is in `PALETTES` (`theme.ts`), which `followTheme()` writes to CSS variables; `usePalette()` passes it to what draws on a canvas (`grid/gridTheme.ts`, `chart/figure.ts`), so write no colour elsewhere. `theme.test.ts` fails when text has less than 4.5:1 contrast. The choice is kept in `localStorage`. So are the panel sizes (`panelSizes.ts`), one per panel, because which panels are open changes. Theme colours must not reuse Tailwind size names such as `base`.

After every file edit, `uv run ruff check . && uv run mypy .` must pass. `.claude/settings.json` runs it for edit tools; run it yourself after editing through the shell.

## Quality gate

```bash
uv sync
pnpm install
scripts/check.sh
```

`scripts/check.sh` must pass before any change is done. It needs Node 24 (`nvm use` reads `.nvmrc`), `pnpm` 10 on PATH (`npm install -g pnpm@10.34.10`) and a Rust toolchain with the Tauri system libraries (see `README.md`).

Rules, all of which apply to new code:

- No stubs: no function body that is only `...`, `pass`, a docstring or `raise NotImplementedError`. Protocol methods, `@abstractmethod` and `@overload` are exempt.
- Zero warnings. Fix the code. Do not add `noqa`, `type: ignore` or `eslint-disable`; the gate ignores or rejects them.
- Nesting depth is at most 2 blocks inside a function.
- No inline expressions: no ternaries, lambdas or walrus in Python; no ternaries, inline callbacks or computed JSX props in TypeScript.
- No duplicate code (jscpd, 0% threshold, 40 tokens) and no duplicate functions.
- Strict typing: Pyright `strict`, mypy `strict` with explicit `Any` banned (the Pydantic plugin is required for `BaseModel` to pass), `tsc` strict plus `typescript-eslint` `strictTypeChecked`.

Comments:

- Comment only critical, error-prone code, not everywhere. Keep each one very short.
- Ask before adding a comment.
- Never put critical information (secrets, credentials, security details, anything sensitive) in a comment without asking first.

ESLint stays on 9 and TypeScript on 6.0: ESLint 10 needs Node 22.18 or newer, and `typescript-eslint` does not support TypeScript 7.

- `doc/explainer/desc.md`: vision, components, constraints, initial release scope
- `doc/explainer/sys-des.md`: architecture, state machines, operation contracts, metadata ER model, process layout (Mermaid)
- `doc/explainer/stack.md`: chosen technology per component, each staged Core / Next / Later
- `doc/mockup/mock_wireframe.png`: main workspace layout

## What is being built

DataWorkbench AI: a local-first desktop IDE for structured data analysis. The spreadsheet is the central workspace, and the selection drives the inspector, statistics and charts. An optional AI copilot plans operations; the local engine executes them.

## Architecture

Two main processes, designed as a modular monolith:

1. **Tauri v2 desktop**: React/TypeScript WebView plus a Rust core. Rust owns the sidecar lifecycle, relays between the WebView (Tauri IPC) and the backend (authenticated loopback HTTP, SSE for progress and events), and reads API keys from the OS credential manager.
2. **Python sidecar** (FastAPI, packaged with PyInstaller): hosts the Interconnect, job controller and AI controller, and dispatches CPU work to a bounded pool of analytical worker processes.

**The Interconnect is the key abstraction.** GUI forms, AI tool calls and pipeline replay all submit the same typed `OperationRequest`, checked against a shared operation registry (`OperationDefinition`: parameter schema, accepted types, handler, effect type, preview support, approval policy). The path is: resolve dataset/version/scope → validate → enforce policy → dispatch job → registered handler → typed `OperationResult` → persist → emit `WorkspaceEvent`. Add an analytical capability by registering an operation, not by adding a GUI-only or AI-only path.

**Data model.** Imported sources are immutable. Data-changing operations go preview → approval → commit, and a commit rechecks that the input version is still current (if stale, preview again) before atomically writing a new dataset version and its operation record. Filtering, sorting and inspection are view-only queries and create no version. Parquet holds datasets and checkpoints; SQLite (SQLAlchemy/Alembic) holds metadata and operation history. Rows have stable IDs, and cached query results and profiles are keyed by version.

**AI flow.** Try the offline parser first, then a cloud provider if allowed and configured (Groq, with OpenRouter free models as fallback). Model output is only a structured plan, which goes through the Interconnect like any other request, inside a bounded plan/validate/execute loop. If no provider is available, control returns to the GUI.

## Constraints that shape implementation

- The AI never supplies numerical results; it interprets verified engine output.
- Never execute unrestricted model-generated code or SQL. Permissions are enforced independently of model output, and AI-initiated dataset modifications need explicit user approval.
- Raw records are not sent to the cloud by default. Schema, identifiers and aggregate statistics also count as potentially sensitive.
- Cloud AI is optional and BYOK: no bundled secrets, no required local LLM, no silent selection of paid models. Manual analytics must work fully offline.
- Failed or cancelled operations must not corrupt committed data.
- The grid is virtualised with paginated data access. The benchmark target is 1M rows × 20 columns on a 16 GB machine.
- Formats are CSV, TSV, Parquet and, for import only, Excel (`.xlsx`, `.xlsm`). Unstructured data, AutoML, cloud collaboration and dashboard publishing are out of initial scope.

## Build order

Follow the stages in `stack.md`. Core covers import, grid, profiling, cleaning, versioning, basic charts and export. Encoding, temporal features and statistical tests come incrementally after it. The copilot is integrated only once the shared operation contract works reliably.

Planned tooling not yet set up: Playwright. The native window has no automated test; check changes to it by running `pnpm app`.

## Known doc conflict

The wireframe labels the copilot "Local AI (Ollama)", but the written docs specify optional cloud inference with BYOK and list no Ollama support. Confirm with the user before building provider UI from the mockup.
