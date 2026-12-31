"""Long work runs in processes that can be stopped without harm."""

import os
import time
from collections.abc import Callable, Generator
from concurrent.futures import Future, ThreadPoolExecutor
from functools import partial
from pathlib import Path

import polars as pl
import psutil
import pytest

from dataworkbench.contracts import (
    ErrorCode,
    ExecutionMode,
    OperationFailedError,
    OperationRequest,
    OperationResult,
    RequestSource,
)
from dataworkbench.jobs import PROCESSES, WAITING, JobInfo, Jobs, Report
from tests.engine import Engine, error_code, open_engine

PATIENCE = 20
REQUEST = OperationRequest(
    request_id="r", source=RequestSource.GUI, workspace_id="w", operation_id="example"
)


def wait_for_file(path: Path, report: Report) -> int:
    """Report the process, then work until a file appears."""
    report(str(os.getpid()), 0.5)
    while not path.exists():
        time.sleep(0.01)
    return os.getpid()


def measure(text: str, _report: Report) -> int:
    """Count characters, so that the work itself can be large."""
    return len(text)


def process_id(_report: Report) -> int:
    """Finish at once."""
    return os.getpid()


def refuse(_report: Report) -> int:
    """Fail in an expected way."""
    raise OperationFailedError(ErrorCode.FILE_MALFORMED, "Bad file.")


def die(_report: Report) -> int:
    """End as the system does when memory runs out."""
    psutil.Process().kill()
    return 0


def until(ready: Callable[[], bool]) -> None:
    """Wait for a condition, failing rather than hanging."""
    limit = time.monotonic() + PATIENCE
    while not ready():
        assert time.monotonic() < limit
        time.sleep(0.005)


def queued(jobs: Jobs, started: int, waiting: int) -> bool:
    """Tell whether this many jobs started and this many wait behind them."""
    found = [job.step == WAITING for job in jobs.listed()]
    return found == [False] * started + [True] * waiting


def working(jobs: Jobs, count: int) -> bool:
    """Tell whether this many jobs have reported from their process."""
    return [job.step.isdigit() for job in jobs.listed()] == [True] * count


def code_of(future: Future[int]) -> ErrorCode:
    """Return why a job failed."""
    with pytest.raises(OperationFailedError) as caught:
        _ = future.result(PATIENCE)
    return caught.value.error.code


@pytest.fixture
def jobs() -> Generator[Jobs]:
    """Provide a runner of its own, closed after the test."""
    opened = Jobs()
    yield opened
    opened.close()


@pytest.fixture
def engine(tmp_path: Path, jobs: Jobs) -> Generator[Engine]:
    """Provide an engine whose workers can be killed without affecting others."""
    opened = open_engine(tmp_path / "workspace", jobs=jobs)
    yield opened
    opened.close()


@pytest.fixture
def threads(jobs: Jobs) -> Generator[ThreadPoolExecutor]:
    """Provide simultaneous requests, cancelled first so a failure cannot hang."""
    with ThreadPoolExecutor(8) as pool:
        yield pool
        jobs.close()


def test_work_leaves_the_engine_process_and_reuses_a_worker(jobs: Jobs) -> None:
    """A second job does not wait for another process to start."""
    jobs.warm()
    first = jobs.run(REQUEST, "One", process_id)
    assert first != os.getpid()
    assert jobs.run(REQUEST, "Two", process_id) == first
    assert jobs.listed() == []


def test_expected_failures_keep_their_code(jobs: Jobs) -> None:
    """A refusal crosses the process boundary, and the worker survives it."""
    before = jobs.run(REQUEST, "One", process_id)
    with pytest.raises(OperationFailedError, match=r"Bad file\.") as caught:
        _ = jobs.run(REQUEST, "Two", refuse)
    assert caught.value.error.code is ErrorCode.FILE_MALFORMED
    assert jobs.run(REQUEST, "Three", process_id) == before


def test_a_dead_worker_is_reported_and_replaced(jobs: Jobs) -> None:
    """Running out of memory ends one job, not the engine."""
    with pytest.raises(OperationFailedError, match="stopped unexpectedly") as caught:
        _ = jobs.run(REQUEST, "One", die)
    assert caught.value.error.code is ErrorCode.JOB_STOPPED
    assert jobs.run(REQUEST, "Two", process_id) != os.getpid()


def test_a_third_job_waits_its_turn(
    jobs: Jobs, threads: ThreadPoolExecutor, tmp_path: Path
) -> None:
    """Two run at once, and the rest start in order."""
    go = tmp_path / "go"
    work = partial(wait_for_file, go)
    running = [threads.submit(jobs.run, REQUEST, "Busy", work) for _ in range(2)]
    until(partial(working, jobs, 2))
    last = threads.submit(jobs.run, REQUEST, "Last", process_id)
    until(partial(queued, jobs, 2, 1))
    assert [job.fraction for job in jobs.listed()] == [0.5, 0.5, None]
    go.touch()
    pids = {future.result(PATIENCE) for future in running}
    assert last.result(PATIENCE) in pids


def test_cancelling_ends_the_process(
    jobs: Jobs, threads: ThreadPoolExecutor, tmp_path: Path
) -> None:
    """Both waiting and running jobs stop, and room is made for others."""
    work = partial(wait_for_file, tmp_path / "never")
    running = [threads.submit(jobs.run, REQUEST, "Busy", work) for _ in range(2)]
    until(partial(working, jobs, 2))
    waiting = threads.submit(jobs.run, REQUEST, "Waiting", work)
    until(partial(queued, jobs, 2, 1))
    first, _second, last = jobs.listed()
    jobs.cancel(last.job_id)
    assert code_of(waiting) is ErrorCode.CANCELLED
    jobs.cancel(first.job_id)
    assert not psutil.pid_exists(int(first.step))
    until(partial(working, jobs, 1))
    assert jobs.run(REQUEST, "Next", process_id) != int(first.step)
    with pytest.raises(OperationFailedError, match="already finished"):
        jobs.cancel(first.job_id)
    jobs.close()
    assert {code_of(future) for future in running} == {ErrorCode.CANCELLED}


@pytest.fixture
def lingering_pipes(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Keep each worker's pipe open here until it starts, as Windows does."""
    kept: list[int] = []
    open_pipe = PROCESSES.Pipe

    def pipe() -> object:
        ends = open_pipe()
        if os.name == "posix":
            kept.append(os.dup(ends[1].fileno()))
        return ends

    monkeypatch.setattr(PROCESSES, "Pipe", pipe)
    yield
    for descriptor in kept:
        os.close(descriptor)


@pytest.mark.usefixtures("lingering_pipes")
@pytest.mark.parametrize("size", [1, 2_000_000])
def test_cancelling_works_before_the_process_is_ready(
    jobs: Jobs, threads: ThreadPoolExecutor, size: int
) -> None:
    """A worker killed while starting must not leave its request waiting."""
    work = partial(measure, "a" * size)
    future = threads.submit(jobs.run, REQUEST, "Early", work)
    until(partial(queued, jobs, 1, 0))
    [job] = jobs.listed()
    assert job.step == "Starting"
    jobs.cancel(job.job_id)
    assert code_of(future) is ErrorCode.CANCELLED
    assert jobs.listed() == []


def test_closing_leaves_no_process(
    jobs: Jobs, threads: ThreadPoolExecutor, tmp_path: Path
) -> None:
    """Running, waiting and later jobs are all cancelled."""
    work = partial(wait_for_file, tmp_path / "never")
    found = [threads.submit(jobs.run, REQUEST, "Busy", work) for _ in range(3)]
    until(partial(queued, jobs, 2, 1))
    until(partial(running_pids, jobs, 2))
    pids = [int(job.step) for job in jobs.listed()[:2]]
    jobs.close()
    assert {code_of(future) for future in found} == {ErrorCode.CANCELLED}
    assert not any(map(psutil.pid_exists, pids))
    with pytest.raises(OperationFailedError, match="cancelled"):
        _ = jobs.run(REQUEST, "Late", process_id)


def running_pids(jobs: Jobs, count: int) -> bool:
    """Tell whether this many jobs named their process."""
    return sum(job.step.isdigit() for job in jobs.listed()) == count


def listed(engine: Engine) -> list[JobInfo]:
    """List the jobs as the interface does."""
    result = engine.interconnect.submit(engine.request("job.list", {}))
    assert result.data is not None
    found = result.data["jobs"]
    assert isinstance(found, list)
    return [JobInfo.model_validate(job) for job in found]


def cancel_when_listed(
    engine: Engine, threads: ThreadPoolExecutor, request: OperationRequest
) -> tuple[JobInfo, OperationResult]:
    """Submit a slow request and cancel it through the Interconnect."""
    pending = threads.submit(engine.interconnect.submit, request)
    until(partial(is_listed, engine))
    [job] = listed(engine)
    cancel = engine.request("job.cancel", {"job_id": job.job_id})
    stopped = engine.interconnect.submit(cancel)
    assert stopped.error is None
    return job, pending.result(PATIENCE)


def is_listed(engine: Engine) -> bool:
    """Tell whether a job has started."""
    return any(job.step != WAITING for job in listed(engine))


def test_a_cancelled_import_leaves_nothing(
    engine: Engine, threads: ThreadPoolExecutor, tmp_path: Path
) -> None:
    """Neither files nor a dataset remain, and importing again works."""
    source = tmp_path / "big.csv"
    pl.DataFrame({"a": range(3_000_000)}).write_csv(source)
    request = engine.request("dataset.import", {"path": str(source)})
    job, result = cancel_when_listed(engine, threads, request)
    assert (job.title, job.dataset_id) == ("Import big.csv", None)
    assert error_code(result) is ErrorCode.CANCELLED
    assert engine.published() == []
    assert engine.metadata.datasets() == []
    assert engine.load(source).error is None


def test_a_cancelled_preview_changes_nothing(
    engine: Engine, threads: ThreadPoolExecutor, tmp_path: Path
) -> None:
    """The dataset keeps its version and no preview file is left."""
    source = tmp_path / "big.parquet"
    pl.DataFrame({"a": range(3_000_000)}).write_parquet(source)
    dataset = engine.load_id(source)
    request = engine.request("clean.remove_duplicates", {}, dataset, 1)
    preview = request.model_copy(update={"execution_mode": ExecutionMode.PREVIEW})
    job, result = cancel_when_listed(engine, threads, preview)
    assert (job.title, job.dataset_id) == ("Preview: remove duplicates", dataset)
    assert error_code(result) is ErrorCode.CANCELLED
    assert list((engine.root / "staging").glob("*/*")) == []
    assert engine.metadata.datasets()[0].current_version == 1


def test_a_cancelled_copy_leaves_nothing(
    engine: Engine, threads: ThreadPoolExecutor, tmp_path: Path
) -> None:
    """Only the original remains, and its name is still free."""
    source = tmp_path / "big.parquet"
    pl.DataFrame({"a": range(20_000_000)}).write_parquet(source)
    dataset = engine.load_id(source)
    request = engine.request("dataset.save_as", {"name": "Copy"}, dataset, 1)
    job, result = cancel_when_listed(engine, threads, request)
    assert (job.title, job.dataset_id) == ("Save Copy", dataset)
    assert error_code(result) is ErrorCode.CANCELLED
    assert [path.name for path in engine.published()] == [dataset]
    assert [found.name for found in engine.metadata.datasets()] == ["big.parquet"]
    assert engine.interconnect.submit(request).error is None


def test_only_the_user_can_cancel(engine: Engine) -> None:
    """The AI must not stop work the user started."""
    request = engine.request("job.cancel", {"job_id": "any"})
    forged = request.model_copy(update={"source": RequestSource.AI})
    refused = engine.interconnect.submit(forged)
    assert error_code(refused) is ErrorCode.APPROVAL_REQUIRED
    missing = engine.interconnect.submit(request)
    assert error_code(missing) is ErrorCode.JOB_NOT_FOUND
    assert listed(engine) == []
