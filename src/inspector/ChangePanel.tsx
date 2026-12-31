import { useState, type FormEvent, type ReactElement } from "react";

import type { CleaningId, ColumnInfo, Parameters, Target } from "../engine/contracts";
import { named, SelectField, TextField, type Choice } from "../fields";
import { kindOf } from "../format";
import type { CleaningTool, Draft } from "../workspace/sheets";
import { useWorkspace } from "../workspace/store";
import { ChangePreview } from "./ChangePreview";
import { useChange } from "./useChange";

interface FormProps {
  columns: ColumnInfo[];
  values: Draft;
  set: (name: string) => (value: string) => void;
}

interface Definition {
  operationId: CleaningId;
  title: string;
  defaults: Draft;
  Fields: (props: FormProps) => ReactElement;
  toParameters: (values: Draft, columns: ColumnInfo[]) => Parameters;
}

const ALL_COLUMNS = "";
const FILL_METHODS = [
  { value: "value", label: "A value" },
  { value: "mean", label: "Mean" },
  { value: "median", label: "Median" },
  { value: "most_common", label: "Most common value" },
  { value: "previous", label: "Previous cell" },
  { value: "next", label: "Next cell" },
];
const KEEP = [
  { value: "first", label: "First of each" },
  { value: "last", label: "Last of each" },
];
const TARGETS = [
  { value: "integer", label: "Whole number" },
  { value: "number", label: "Number" },
  { value: "text", label: "Text" },
  { value: "boolean", label: "True or false" },
  { value: "date", label: "Date" },
  { value: "datetime", label: "Date and time" },
];
const ON_ERROR = [
  { value: "stop", label: "Stop and tell me" },
  { value: "blank", label: "Make them blank" },
];

function read(values: Draft, name: string): string {
  return values[name] ?? "";
}

function toChoice({ name }: ColumnInfo): Choice {
  return named(name);
}

function isBoolean({ name, dtype }: ColumnInfo, column: string | undefined): boolean {
  return name === column && kindOf(dtype) === "boolean";
}

function ColumnField({ columns, values, set }: FormProps): ReactElement {
  return (
    <SelectField
      label="Column"
      value={read(values, "column")}
      onChange={set("column")}
      choices={columns.map(toChoice)}
    />
  );
}

function FillFields(props: FormProps): ReactElement {
  const { values, set } = props;
  let value: ReactElement | null = null;
  if (values["method"] === "value") {
    value = (
      <TextField label="Value" value={read(values, "value")} onChange={set("value")} />
    );
  }
  return (
    <>
      <ColumnField {...props} />
      <SelectField
        label="Fill with"
        value={read(values, "method")}
        onChange={set("method")}
        choices={FILL_METHODS}
      />
      {value}
    </>
  );
}

function fillParameters(values: Draft, columns: ColumnInfo[]): Parameters {
  const { column = "", method = "", value = "" } = values;
  if (method !== "value") {
    return { column, method };
  }
  function matches(item: ColumnInfo): boolean {
    return isBoolean(item, column);
  }
  const isTruth = value === "true" || value === "false";
  if (isTruth && columns.some(matches)) {
    return { column, method, value: value === "true" };
  }
  return { column, method, value };
}

function DuplicateFields({ columns, values, set }: FormProps): ReactElement {
  const choices = [
    { value: ALL_COLUMNS, label: "Every column" },
    ...columns.map(toChoice),
  ];
  return (
    <>
      <SelectField
        label="Rows are duplicates when they match in"
        value={read(values, "match")}
        onChange={set("match")}
        choices={choices}
      />
      <SelectField
        label="Keep"
        value={read(values, "keep")}
        onChange={set("keep")}
        choices={KEEP}
      />
    </>
  );
}

function duplicateParameters({ match = "", keep = "" }: Draft): Parameters {
  if (match === ALL_COLUMNS) {
    return { keep };
  }
  return { keep, columns: [match] };
}

function TypeFields(props: FormProps): ReactElement {
  const { columns, values, set } = props;
  function isText({ name, dtype }: ColumnInfo): boolean {
    return name === values["column"] && kindOf(dtype) === "text";
  }
  let format: ReactElement | null = null;
  if (readsDates(values) && columns.some(isText)) {
    format = (
      <TextField
        label="Date format (ISO if empty)"
        value={read(values, "format")}
        onChange={set("format")}
        placeholder="%d/%m/%Y"
      />
    );
  }
  return (
    <>
      <ColumnField {...props} />
      <SelectField
        label="New type"
        value={read(values, "target")}
        onChange={set("target")}
        choices={TARGETS}
      />
      {format}
      <SelectField
        label="Cells that do not fit"
        value={read(values, "on_error")}
        onChange={set("on_error")}
        choices={ON_ERROR}
      />
    </>
  );
}

function readsDates(values: Draft): boolean {
  return values["target"] === "date" || values["target"] === "datetime";
}

function typeParameters(values: Draft): Parameters {
  const { column = "", target = "", on_error = "", format = "" } = values;
  if (format === "" || !readsDates(values)) {
    return { column, target, on_error };
  }
  return { column, target, on_error, date_format: format };
}

const DEFINITIONS: Record<CleaningTool, Definition> = {
  fill: {
    operationId: "clean.fill_blanks",
    title: "Fill blanks",
    defaults: { method: "value" },
    Fields: FillFields,
    toParameters: fillParameters,
  },
  duplicates: {
    operationId: "clean.remove_duplicates",
    title: "Remove duplicates",
    defaults: { keep: "first" },
    Fields: DuplicateFields,
    toParameters: duplicateParameters,
  },
  type: {
    operationId: "clean.change_type",
    title: "Change type",
    defaults: { target: "text", on_error: "stop" },
    Fields: TypeFields,
    toParameters: typeParameters,
  },
};

export function ChangePanel({
  tool,
  target,
  columns,
}: {
  tool: CleaningTool;
  target: Target;
  columns: ColumnInfo[];
}): ReactElement {
  const { column, filters, draft, setDraft, chooseTool } = useWorkspace();
  const { operationId, title, defaults, Fields, toParameters } = DEFINITIONS[tool];
  const version = String(target.version);
  let initial: Draft = { ...defaults, column: column ?? columns[0]?.name ?? "" };
  if (draft["version"] === version) {
    initial = draft;
  }
  const [values, setValues] = useState<Draft>(initial);
  const change = useChange(operationId, target);

  function set(name: string): (value: string) => void {
    return function update(value) {
      change.discard();
      const next = { ...values, [name]: value, version };
      setValues(next);
      setDraft(next);
    };
  }
  function preview(event: FormEvent): void {
    event.preventDefault();
    change.discard();
    change.preview(toParameters(values, columns));
  }
  function close(): void {
    chooseTool("column");
  }

  let scope: ReactElement | null = null;
  if (filters.length > 0) {
    scope = (
      <p className="text-warn">
        This changes the whole dataset, not only the filtered rows.
      </p>
    );
  }
  let details: ReactElement | null = null;
  if (change.result !== undefined) {
    details = (
      <>
        <ChangePreview result={change.result} />
        <button
          type="button"
          className="button button-primary w-full justify-center"
          disabled={change.busy}
          onClick={change.commit}
        >
          Apply change
        </button>
      </>
    );
  }
  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <h2 className="text-base font-semibold">{title}</h2>
      {scope}
      <form className="space-y-3" onSubmit={preview}>
        <Fields columns={columns} values={values} set={set} />
        <div className="flex gap-2">
          <button type="submit" className="button" disabled={change.busy}>
            Preview
          </button>
          <button type="button" className="button" onClick={close}>
            Cancel
          </button>
        </div>
      </form>
      {details}
    </div>
  );
}
