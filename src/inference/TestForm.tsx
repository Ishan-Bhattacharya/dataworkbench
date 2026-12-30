import { useState, type ReactElement, type SyntheticEvent } from "react";

import type { ColumnInfo, Json, TestName } from "../engine/contracts";
import { named, SelectField, TextField, type Choice } from "../fields";
import { cellText } from "../format";
import { useWorkspace } from "../workspace/store";
import {
  groupsOf,
  QUESTIONS,
  SLOTS,
  testsFor,
  type QuestionKind,
  type Slot,
  type SlotColumns,
} from "./questions";

function toChoice({ name }: ColumnInfo): Choice {
  return named(name);
}

function toLabel(label: Json): Choice {
  return { value: JSON.stringify(label), label: cellText(label) };
}

function ValueField(): ReactElement {
  const { test, chooseTest } = useWorkspace();
  const [value, setValue] = useState(test.value);
  function submit(event: SyntheticEvent): void {
    event.preventDefault();
    chooseTest({ value });
  }
  return (
    <form className="space-y-2" onSubmit={submit}>
      <TextField label="Compare with" value={value} onChange={setValue} />
      <button type="submit" className="button">
        Compare
      </button>
    </form>
  );
}

function GroupFields({ labels }: { labels: Json[] }): ReactElement | null {
  const { test, chooseTest } = useWorkspace();
  const groups = groupsOf(test, labels);
  if (groups === null) {
    return null;
  }
  const [first, second] = groups;
  function choicesWithout(taken: Json): Choice[] {
    function isFree(label: Json): boolean {
      return label !== taken;
    }
    return labels.filter(isFree).map(toLabel);
  }
  function chooseFirst(label: string): void {
    chooseTest({ firstGroup: JSON.parse(label) as Json, secondGroup: second });
  }
  function chooseSecond(label: string): void {
    chooseTest({ firstGroup: first, secondGroup: JSON.parse(label) as Json });
  }
  function swap(): void {
    chooseTest({ firstGroup: second, secondGroup: first });
  }
  return (
    <>
      <SelectField
        label="First group"
        value={JSON.stringify(first)}
        onChange={chooseFirst}
        choices={choicesWithout(second)}
      />
      <SelectField
        label="Second group"
        value={JSON.stringify(second)}
        onChange={chooseSecond}
        choices={choicesWithout(first)}
      />
      <button type="button" className="button" onClick={swap}>
        Swap groups
      </button>
    </>
  );
}

export function TestForm({
  slots,
  labels,
}: {
  slots: SlotColumns;
  labels: Json[];
}): ReactElement {
  const { test, chooseTest } = useWorkspace();
  const tests = testsFor(test.kind);
  function isChosen({ value }: Choice): boolean {
    return value === test.test;
  }
  const chosen = tests.find(isChosen) ?? tests[0];
  const chosenName = chosen?.value ?? "";
  function ask(kind: string): void {
    chooseTest({ kind: kind as QuestionKind, test: null });
  }
  function chooseName(name: string): void {
    chooseTest({ test: name as TestName });
  }
  function toField([slot, label]: [Slot, string]): ReactElement {
    function choose(column: string): void {
      chooseTest({ [slot]: column });
    }
    const column = slots.used[slot] ?? "";
    return (
      <SelectField
        key={slot}
        label={label}
        value={column}
        onChange={choose}
        choices={slots.options[slot].map(toChoice)}
      />
    );
  }
  let extra: ReactElement | null = null;
  if (test.kind === "one_average") {
    extra = <ValueField />;
  }
  if (test.kind === "two_groups") {
    extra = <GroupFields labels={labels} />;
  }
  return (
    <div className="w-76 shrink-0 space-y-3 overflow-y-auto border-r border-line p-3">
      <SelectField
        label="Question"
        value={test.kind}
        onChange={ask}
        choices={QUESTIONS}
      />
      {SLOTS[test.kind].map(toField)}
      {extra}
      <SelectField
        label="Test"
        value={chosenName}
        onChange={chooseName}
        choices={tests}
      />
    </div>
  );
}
