import { describeError } from "../engine/client";
import type { Json, Question } from "../engine/contracts";
import { useProfile, type Shown } from "../engine/queries";
import { useWorkspace } from "../workspace/store";
import { columnsFor, labelsOf, toQuestion, type SlotColumns } from "./questions";

export interface Asked {
  question: Question | string;
  slots: SlotColumns;
  labels: Json[];
}

export function useAsked({ view, columns }: Shown): Asked {
  const { test, column } = useWorkspace();
  const slots = columnsFor(test, columns, column);
  let group: string | null = null;
  if (test.kind === "two_groups") {
    group = slots.used.category ?? null;
  }
  const { data, error } = useProfile(view.target, group, view.filters);
  let labels: Json[] = [];
  let problem: string | null = null;
  if (group !== null) {
    problem = "Looking for groups…";
  }
  if (group !== null && error !== null) {
    problem = describeError(error);
  }
  if (data !== undefined) {
    labels = labelsOf(data.profile.top_values);
    problem = null;
  }
  const question = toQuestion(test, columns, column, problem ?? labels);
  return { question, slots, labels };
}
