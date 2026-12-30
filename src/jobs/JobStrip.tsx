import type { ReactElement } from "react";

import type { JobInfo } from "../engine/contracts";
import { useCancel, useJobs, useWorking } from "../engine/queries";
import { formatDuration } from "../format";

const NOTICEABLE_SECONDS = 0.4;

function isNoticeable({ seconds }: JobInfo): boolean {
  return seconds >= NOTICEABLE_SECONDS;
}

function describeStep({ step, fraction }: JobInfo): string {
  if (fraction === null) {
    return step;
  }
  return `${step} ${Math.floor(fraction * 100).toString()}%`;
}

function Job({ job }: { job: JobInfo }): ReactElement {
  const { mutate, isPending } = useCancel();
  function cancel(): void {
    mutate(job);
  }
  return (
    <li className="flex items-center gap-3">
      <span className="min-w-0 truncate font-medium" title={job.title}>
        {job.title}
      </span>
      <span className="whitespace-nowrap text-muted">{describeStep(job)}</span>
      <span className="ml-auto text-muted tabular-nums">
        {formatDuration(job.seconds)}
      </span>
      <button
        type="button"
        className="button"
        aria-label={`Cancel ${job.title}`}
        disabled={isPending}
        onClick={cancel}
      >
        Cancel
      </button>
    </li>
  );
}

function toJob(job: JobInfo): ReactElement {
  return <Job key={job.job_id} job={job} />;
}

function Jobs(): ReactElement | null {
  const { data = [] } = useJobs();
  const jobs = data.filter(isNoticeable);
  if (jobs.length === 0) {
    return null;
  }
  return (
    <section
      aria-label="Background work"
      className="max-h-40 overflow-y-auto border-t border-line bg-panel px-3 py-2"
    >
      <ul className="space-y-1.5">{jobs.map(toJob)}</ul>
    </section>
  );
}

export function JobStrip(): ReactElement | null {
  if (!useWorking()) {
    return null;
  }
  return <Jobs />;
}
