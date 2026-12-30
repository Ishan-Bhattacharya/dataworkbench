import type { ChangeEvent, ReactElement } from "react";

export interface Choice {
  value: string;
  label: string;
}

interface FieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
}

function toOption({ value, label }: Choice): ReactElement {
  return (
    <option key={value} value={value}>
      {label}
    </option>
  );
}

export function named(value: string): Choice {
  return { value, label: value };
}

export function SelectField({
  label,
  value,
  onChange,
  choices,
}: FieldProps & { choices: Choice[] }): ReactElement {
  function change(event: ChangeEvent<HTMLSelectElement>): void {
    onChange(event.target.value);
  }
  return (
    <label className="block space-y-1">
      <span className="heading">{label}</span>
      <select className="field" value={value} onChange={change}>
        {choices.map(toOption)}
      </select>
    </label>
  );
}

export function TextField({
  label,
  value,
  onChange,
  placeholder,
}: FieldProps & { placeholder?: string }): ReactElement {
  function change(event: ChangeEvent<HTMLInputElement>): void {
    onChange(event.target.value);
  }
  return (
    <label className="block space-y-1">
      <span className="heading">{label}</span>
      <input
        className="field"
        value={value}
        onChange={change}
        placeholder={placeholder}
        spellCheck={false}
      />
    </label>
  );
}
