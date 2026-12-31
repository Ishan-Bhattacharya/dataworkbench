import type { ReactElement } from "react";

import type { Question } from "../engine/contracts";
import { useTest, type Shown, type View } from "../engine/queries";
import { Unfinished } from "../Outcome";
import { TestForm } from "./TestForm";
import { TestResult } from "./TestResult";
import { useAsked } from "./useAsked";

function Answer({ view, question }: { view: View; question: Question }): ReactElement {
  const { data, error, refetch } = useTest(view.target, question, view.filters);
  if (data === undefined) {
    return <Unfinished error={error} retry={refetch} />;
  }
  return <TestResult found={data} />;
}

export function TestSettings(shown: Shown): ReactElement {
  const { slots, labels } = useAsked(shown);
  return <TestForm slots={slots} labels={labels} />;
}

export function TestAnswer(shown: Shown): ReactElement {
  const { question } = useAsked(shown);
  if (typeof question === "string") {
    return <p className="text-muted">{question}</p>;
  }
  return <Answer view={shown.view} question={question} />;
}
