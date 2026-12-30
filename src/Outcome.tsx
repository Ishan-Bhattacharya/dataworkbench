import type { ReactElement } from "react";

import { CancelledError, describeError } from "./engine/client";

function toNote(note: string): ReactElement {
  return <li key={note}>{note}</li>;
}

export function Notes({ notes }: { notes: string[] }): ReactElement | null {
  if (notes.length === 0) {
    return null;
  }
  return <ul className="text-xs text-muted select-text">{notes.map(toNote)}</ul>;
}

function Problem({
  error,
  retry,
}: {
  error: Error;
  retry: () => Promise<unknown>;
}): ReactElement {
  function again(): void {
    void retry();
  }
  let message = (
    <p role="alert" className="text-danger select-text">
      {describeError(error)}
    </p>
  );
  if (error instanceof CancelledError) {
    message = <p className="text-muted">{describeError(error)}</p>;
  }
  return (
    <div className="space-y-2 p-4">
      {message}
      <button type="button" className="button" onClick={again}>
        Calculate again
      </button>
    </div>
  );
}

export function Unfinished({
  error,
  retry,
}: {
  error: Error | null;
  retry: () => Promise<unknown>;
}): ReactElement {
  if (error !== null) {
    return <Problem error={error} retry={retry} />;
  }
  return <p className="p-4 text-muted">Calculating…</p>;
}
