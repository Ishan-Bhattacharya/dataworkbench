import type { ReactElement } from "react";

import { describeError } from "../engine/client";
import type { ColumnInfo, Json, Question } from "../engine/contracts";
import { useProfile, useTest, type View } from "../engine/queries";
import { Unfinished } from "../Outcome";
import { useWorkspace } from "../workspace/store";
import { columnsFor, labelsOf, toQuestion } from "./questions";
import { TestForm } from "./TestForm";
import { TestResult } from "./TestResult";

interface Shown {
  view: View;
  columns: ColumnInfo[];
}

function Answer({ view, question }: { view: View; question: Question }): ReactElement {
  const { data, error, refetch } = useTest(view.target, question, view.filters);
  if (data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  return <TestResult found={data} />;
}

function Asked({
  view,
  columns,
  labels,
}: Shown & { labels: Json[] | string }): ReactElement {
  const { test, column } = useWorkspace();
  const question = toQuestion(test, columns, column, labels);
  let content: ReactElement;
  if (typeof question === "string") {
    content = <p className="text-muted">{question}</p>;
  } else {
    content = <Answer view={view} question={question} />;
  }
  let known: Json[] = [];
  if (typeof labels !== "string") {
    known = labels;
  }
  return (
    <section aria-label="Tests" className="flex h-full bg-panel">
      <TestForm slots={columnsFor(test, columns, column)} labels={known} />
      <div className="min-w-0 flex-1 p-3">{content}</div>
    </section>
  );
}

function AskedOfGroups({
  view,
  columns,
  group,
}: Shown & { group: string }): ReactElement {
  const { data, error } = useProfile(view.target, group, view.filters);
  let labels: Json[] | string = "Looking for groups…";
  if (error !== null) {
    labels = describeError(error);
  }
  if (data !== undefined) {
    labels = labelsOf(data.profile.top_values);
  }
  return <Asked view={view} columns={columns} labels={labels} />;
}

export function TestPanel({ view, columns }: Shown): ReactElement {
  const { test, column } = useWorkspace();
  const { category } = columnsFor(test, columns, column).used;
  if (test.kind === "two_groups" && category !== undefined) {
    return <AskedOfGroups view={view} columns={columns} group={category} />;
  }
  return <Asked view={view} columns={columns} labels={[]} />;
}
