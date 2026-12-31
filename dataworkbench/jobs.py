"""Run long work in separate processes, which can be stopped at any time."""

import multiprocessing
import signal
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from functools import partial
from importlib import import_module
from multiprocessing.connection import Connection, wait
from threading import Condition
from time import monotonic
from uuid import uuid4

from dataworkbench.contracts import (
    Contract,
    ErrorCode,
    OperationError,
    OperationFailedError,
    OperationRequest,
)

MAX_RUNNING = 2
RELEASE_SECONDS = 10
STOP_SECONDS = 2
WAITING = "Waiting"
OPERATIONS = "dataworkbench.operations"
PROCESSES = multiprocessing.get_context("spawn")

type Report = Callable[[str, float | None], None]
type Work[T] = Callable[[Report], T]
type WorkerEnd = Connection[object, Work[object] | None]


@dataclass(frozen=True)
class Progress:
    """What a worker is doing. The fraction is unknown for most steps."""

    step: str
    fraction: float | None


@dataclass(frozen=True)
class Done[T]:
    """The result of finished work."""

    value: T


@dataclass(frozen=True)
class Refused:
    """An expected failure, in a form that can cross processes."""

    error: OperationError


type Message[T] = Progress | Done[T] | Refused


class JobInfo(Contract):
    """Public state of one job."""

    job_id: str
    operation_id: str
    dataset_id: str | None
    title: str
    step: str
    fraction: float | None
    seconds: float


class WorkerStoppedError(Exception):
    """The worker process ended before it finished."""


def attempt[T](work: Work[T], report: Report) -> Done[T] | Refused:
    """Run work, turning expected failures into messages."""
    try:
        return Done(work(report))
    except OperationFailedError as failure:
        return Refused(failure.error)


def next_work(connection: WorkerEnd) -> Work[object] | None:
    """Tell the engine that this process is ready, then wait for work."""
    connection.send(None)
    return connection.recv()


def serve(connection: WorkerEnd) -> None:
    """Run work in a worker process until the engine closes or disappears."""
    _ = signal.signal(signal.SIGINT, signal.SIG_IGN)
    _ = import_module(OPERATIONS)

    def report(step: str, fraction: float | None) -> None:
        connection.send(Progress(step, fraction))

    with suppress(EOFError, BrokenPipeError):
        for work in iter(partial(next_work, connection), None):
            connection.send(attempt(work, report))


class Worker:
    """A process that runs one piece of work at a time."""

    def __init__(self) -> None:
        """Start the process; it is ready once its imports finish."""
        super().__init__()
        self._connection, theirs = PROCESSES.Pipe()
        self._process = PROCESSES.Process(target=serve, args=(theirs,), daemon=True)
        self._process.start()
        theirs.close()
        self._broken = False

    @property
    def alive(self) -> bool:
        """Tell whether the process can still take work."""
        return not self._broken and self._process.is_alive()

    def run[T](self, work: Work[T], advance: Callable[[Progress], None]) -> T:
        """Send work to the process and wait for its result."""
        try:
            self._await_message()
            self._connection.recv()
            self._connection.send(work)
            self._await_message()
            message: Message[T] = self._connection.recv()
            while isinstance(message, Progress):
                advance(message)
                self._await_message()
                message = self._connection.recv()
        except (EOFError, OSError) as error:
            self._broken = True
            raise WorkerStoppedError from error
        if isinstance(message, Refused):
            raise OperationFailedError(message.error.code, message.error.message)
        return message.value

    def _await_message(self) -> None:
        """Wait for a message, or fail if the process ended without one.

        Windows can keep the pipe of a dead process open, so its end is not enough.
        """
        _ = wait([self._connection, self._process.sentinel])
        if not self._connection.poll():
            raise EOFError

    def kill(self) -> None:
        """End the process at once, whatever it is doing."""
        self._process.kill()
        self._process.join()

    def close(self) -> None:
        """Let an idle process end by itself."""
        with suppress(OSError):
            self._connection.send(None)
        self._process.join(STOP_SECONDS)
        self.kill()
        self._connection.close()


def new_id() -> str:
    """Return an identifier that no other job has."""
    return str(uuid4())


@dataclass(eq=False)
class Job:
    """One piece of work that is waiting or running."""

    request: OperationRequest
    title: str
    job_id: str = field(default_factory=new_id)
    progress: Progress = Progress(WAITING, None)
    started: float = field(default_factory=monotonic)
    worker: Worker | None = None
    cancelled: bool = False

    def advance(self, progress: Progress) -> None:
        """Remember the latest step."""
        self.progress = progress

    def stop(self) -> None:
        """Mark the job as cancelled and end its process."""
        self.cancelled = True
        if self.worker is not None:
            self.worker.kill()

    def info(self) -> JobInfo:
        """Describe the job for callers."""
        return JobInfo(
            job_id=self.job_id,
            operation_id=self.request.operation_id,
            dataset_id=self.request.dataset_id,
            title=self.title,
            step=self.progress.step,
            fraction=self.progress.fraction,
            seconds=monotonic() - self.started,
        )


def cancelled() -> OperationFailedError:
    """Build the failure of a job that was cancelled."""
    return OperationFailedError(ErrorCode.CANCELLED, "The work was cancelled.")


def usable(worker: Worker) -> Worker:
    """Return a worker for the next job, replacing one that has ended."""
    if worker.alive:
        return worker
    return Worker()


class Jobs:
    """Runs a limited number of jobs at once and keeps idle workers ready."""

    def __init__(self) -> None:
        """Start without any process."""
        super().__init__()
        self._changed = Condition()
        self._jobs: dict[str, Job] = {}
        self._idle: list[Worker] = []
        self._closed = False

    def warm(self) -> None:
        """Start a worker before it is needed."""
        with self._changed:
            self._idle.append(Worker())

    def run[T](self, request: OperationRequest, title: str, work: Work[T]) -> T:
        """Run work in a worker process and wait for its result."""
        job = Job(request, title)
        with self._changed:
            self._jobs[job.job_id] = job
        try:
            value = self._assign(job).run(work, job.advance)
        except WorkerStoppedError as error:
            if job.cancelled:
                raise cancelled() from error
            raise OperationFailedError(
                ErrorCode.JOB_STOPPED,
                "The work stopped unexpectedly, perhaps because memory ran out."
                " Nothing was changed.",
            ) from error
        finally:
            self._finish(job)
        if job.cancelled:
            raise cancelled()
        return value

    def listed(self) -> list[JobInfo]:
        """Describe every waiting or running job, oldest first."""
        with self._changed:
            return [job.info() for job in self._jobs.values()]

    def cancel(self, job_id: str) -> None:
        """Stop a job, or fail if it has already finished."""
        with self._changed:
            job = self._jobs.get(job_id)
            if job is None:
                raise OperationFailedError(
                    ErrorCode.JOB_NOT_FOUND, "That job has already finished."
                )
            job.stop()
            self._changed.notify_all()

    def stop_for(self, dataset_id: str) -> None:
        """Cancel every job of a dataset and wait until they have ended."""
        with self._changed:
            for job in self._concerning(dataset_id):
                job.stop()
            self._changed.notify_all()
            _ = self._changed.wait_for(
                partial(self._is_free, dataset_id), RELEASE_SECONDS
            )

    def _concerning(self, dataset_id: str) -> list[Job]:
        return [
            job for job in self._jobs.values() if job.request.dataset_id == dataset_id
        ]

    def _is_free(self, dataset_id: str) -> bool:
        return not self._concerning(dataset_id)

    def close(self) -> None:
        """Cancel every job and end every process."""
        with self._changed:
            self._closed = True
            for job in self._jobs.values():
                job.stop()
            idle, self._idle = self._idle, []
            self._changed.notify_all()
        for worker in idle:
            worker.close()

    def _may_start(self, job: Job) -> bool:
        waiting = [other for other in self._jobs.values() if other.worker is None]
        has_room = len(self._jobs) - len(waiting) < MAX_RUNNING
        return job.cancelled or self._closed or (has_room and waiting[0] is job)

    def _assign(self, job: Job) -> Worker:
        with self._changed:
            _ = self._changed.wait_for(partial(self._may_start, job))
            if job.cancelled or self._closed:
                raise cancelled()
            self._idle = [worker for worker in self._idle if worker.alive]
            if not self._idle:
                self._idle.append(Worker())
            job.worker = self._idle.pop(0)
            job.advance(Progress("Starting", None))
            self._changed.notify_all()
            return job.worker

    def _finish(self, job: Job) -> None:
        with self._changed:
            del self._jobs[job.job_id]
            if job.worker is not None and not self._closed:
                self._idle.append(usable(job.worker))
            self._changed.notify_all()
