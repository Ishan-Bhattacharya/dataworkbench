import {
  useRef,
  useState,
  useEffect,
  type ChangeEvent,
  type FormEvent,
  type KeyboardEvent,
  type ReactElement,
} from "react";
import type { UseMutationResult } from "@tanstack/react-query";

export type Rename = UseMutationResult<void, Error, string>;

export function NameField({
  name,
  rename,
  close,
}: {
  name: string;
  rename: Rename;
  close: () => void;
}): ReactElement {
  const [value, setValue] = useState(name);
  const input = useRef<HTMLInputElement>(null);
  const { mutate, isPending } = rename;
  function selectAll(): void {
    input.current?.focus();
    input.current?.select();
  }
  useEffect(selectAll, []);
  function change(event: ChangeEvent<HTMLInputElement>): void {
    setValue(event.target.value);
  }
  function save(): void {
    const wanted = value.trim();
    if (isPending) {
      return;
    }
    if (wanted === "" || wanted === name) {
      close();
      return;
    }
    mutate(wanted, { onSuccess: close });
  }
  function submit(event: FormEvent): void {
    event.preventDefault();
    save();
  }
  function press(event: KeyboardEvent): void {
    if (event.key === "Escape") {
      close();
    }
  }
  return (
    <form className="min-w-0 flex-1 p-1" onSubmit={submit}>
      <input
        ref={input}
        className="field"
        aria-label={`New name for ${name}`}
        maxLength={200}
        value={value}
        onChange={change}
        onKeyDown={press}
        onBlur={save}
      />
    </form>
  );
}
