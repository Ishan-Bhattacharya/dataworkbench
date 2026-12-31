import { X } from "lucide-react";
import type { FormEvent, ReactElement } from "react";

import type { ColumnInfo, Filter, Operator } from "../engine/contracts";
import { named, SelectField, TextField, type Choice } from "../fields";
import { kindOf, type Kind } from "../format";
import { useWorkspace } from "../workspace/store";

const LABELS: Record<Operator, string> = {
  eq: "is",
  ne: "is not",
  gt: "greater than",
  ge: "at least",
  lt: "less than",
  le: "at most",
  contains: "contains",
  starts_with: "starts with",
  ends_with: "ends with",
  is_null: "is blank",
  is_not_null: "is not blank",
};
const ORDERED: Operator[] = ["eq", "ne", "gt", "ge", "lt", "le"];
const BLANKNESS: Operator[] = ["is_null", "is_not_null"];
const OPERATORS: Record<Kind, Operator[]> = {
  number: [...ORDERED, ...BLANKNESS],
  time: [...ORDERED, ...BLANKNESS],
  text: ["contains", "eq", "ne", "starts_with", "ends_with", ...BLANKNESS],
  boolean: ["eq", ...BLANKNESS],
  other: BLANKNESS,
};
const TRUTH = [named("true"), named("false")];

function toChoice(operator: Operator): Choice {
  return { value: operator, label: LABELS[operator] };
}

export function toFilter(
  column: ColumnInfo,
  operator: Operator,
  value: string,
): Filter {
  if (BLANKNESS.includes(operator)) {
    return { column: column.name, operator };
  }
  if (kindOf(column.dtype) === "boolean") {
    return { column: column.name, operator, value: value === "true" };
  }
  return { column: column.name, operator, value };
}

function ValueField({
  kind,
  value,
  onChange,
}: {
  kind: Kind;
  value: string;
  onChange: (value: string) => void;
}): ReactElement {
  if (kind === "boolean") {
    return (
      <SelectField label="Value" value={value} onChange={onChange} choices={TRUTH} />
    );
  }
  return <TextField label="Value" value={value} onChange={onChange} />;
}

function FilterChip({ filter }: { filter: Filter }): ReactElement {
  const { filters, setFilters } = useWorkspace();
  const { column, operator, value = "" } = filter;
  const text = `${column} ${LABELS[operator]} ${String(value)}`.trim();
  function isOther(other: Filter): boolean {
    return other !== filter;
  }
  function remove(): void {
    setFilters(filters.filter(isOther));
  }
  return (
    <li className="flex items-center gap-1 rounded-full bg-raised py-0.5 pr-1 pl-2.5">
      <span className="max-w-64 truncate">{text}</span>
      <button
        type="button"
        className="rounded-full p-0.5 hover:bg-line"
        aria-label={`Remove filter: ${text}`}
        onClick={remove}
      >
        <X size={13} />
      </button>
    </li>
  );
}

function toChip(filter: Filter, index: number): ReactElement {
  return <FilterChip key={index} filter={filter} />;
}

export function FilterChips(): ReactElement | null {
  const { filters } = useWorkspace();
  if (filters.length === 0) {
    return null;
  }
  return (
    <ul className="flex flex-wrap gap-1.5 border-b border-line px-3 py-2">
      {filters.map(toChip)}
    </ul>
  );
}

export function FilterForm({
  columns,
}: {
  columns: ColumnInfo[];
}): ReactElement | null {
  const { column: selected, filters, draft, setFilters, setDraft } = useWorkspace();
  const { chosen, operator = "eq", value = "" } = draft;
  const name = chosen ?? selected;
  function isNamed(item: ColumnInfo): boolean {
    return item.name === name;
  }
  const column = columns.find(isNamed) ?? columns[0];
  if (column === undefined) {
    return null;
  }
  const kind = kindOf(column.dtype);
  const allowed = OPERATORS[kind];
  let current = operator as Operator;
  if (!allowed.includes(current)) {
    current = allowed[0] ?? "is_null";
  }
  let typed = value;
  if (kind === "boolean" && value !== "false") {
    typed = "true";
  }
  const needsValue = !BLANKNESS.includes(current);

  function toName(item: ColumnInfo): Choice {
    return named(item.name);
  }
  function setChosen(next: string): void {
    setDraft({ ...draft, chosen: next });
  }
  function chooseOperator(next: string): void {
    setDraft({ ...draft, operator: next });
  }
  function setValue(next: string): void {
    setDraft({ ...draft, value: next });
  }
  function add(event: FormEvent): void {
    event.preventDefault();
    if (column !== undefined) {
      setFilters([...filters, toFilter(column, current, typed)]);
      setValue("");
    }
  }
  let valueField: ReactElement | null = null;
  if (needsValue) {
    valueField = <ValueField kind={kind} value={typed} onChange={setValue} />;
  }
  const incomplete = needsValue && typed === "";
  return (
    <form aria-label="Add a filter" className="space-y-3" onSubmit={add}>
      <SelectField
        label="Column"
        value={column.name}
        onChange={setChosen}
        choices={columns.map(toName)}
      />
      <SelectField
        label="Condition"
        value={current}
        onChange={chooseOperator}
        choices={allowed.map(toChoice)}
      />
      {valueField}
      <button type="submit" className="button button-primary" disabled={incomplete}>
        Add filter
      </button>
    </form>
  );
}
