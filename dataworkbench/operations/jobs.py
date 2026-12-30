"""See and cancel the work that runs in the background."""

from dataworkbench.contracts import Contract, EffectType, NoParameters
from dataworkbench.jobs import JobInfo
from dataworkbench.registry import ExecutionContext, OperationDefinition, Outcome


class JobList(Contract):
    """Every waiting or running job, oldest first."""

    jobs: list[JobInfo]


class CancelParameters(Contract):
    """Which job to stop."""

    job_id: str


def list_jobs(context: ExecutionContext, _parameters: NoParameters) -> Outcome:
    """Describe the jobs."""
    data = JobList(jobs=context.jobs.listed())
    return Outcome(data.model_dump(mode="json"), None)


def cancel_job(context: ExecutionContext, parameters: CancelParameters) -> Outcome:
    """Stop a job and let its request fail as cancelled."""
    context.jobs.cancel(parameters.job_id)
    return Outcome({}, None)


LIST_JOBS = OperationDefinition("job.list", 1, EffectType.LIST, NoParameters, list_jobs)
CANCEL_JOB = OperationDefinition(
    "job.cancel", 1, EffectType.CONTROL, CancelParameters, cancel_job
)
