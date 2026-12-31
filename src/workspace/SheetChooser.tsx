import { useState, type FormEvent, type ReactElement } from "react";

import type { SheetInfo } from "../engine/contracts";
import { useImport } from "../engine/queries";
import { Dialog } from "./Dialog";
import { fileName } from "./names";
import { useWorkspace, type Workbook } from "./store";

function isShown({ hidden }: SheetInfo): boolean {
  return !hidden;
}

function firstShown(sheets: SheetInfo[]): string[] {
  const first = sheets.find(isShown) ?? sheets[0];
  if (first === undefined) {
    return [];
  }
  return [first.name];
}

function SheetOption({
  sheet,
  chosen,
  choose,
}: {
  sheet: SheetInfo;
  chosen: string[];
  choose: (chosen: string[]) => void;
}): ReactElement {
  const { name, hidden } = sheet;
  const checked = chosen.includes(name);
  function isOther(other: string): boolean {
    return other !== name;
  }
  function flip(): void {
    if (checked) {
      choose(chosen.filter(isOther));
      return;
    }
    choose([...chosen, name]);
  }
  let note: ReactElement | null = null;
  if (hidden) {
    note = <span className="text-muted">hidden in Excel</span>;
  }
  return (
    <label className="flex items-center gap-2 py-1">
      <input
        type="checkbox"
        className="accent-accent"
        checked={checked}
        onChange={flip}
      />
      <span className="min-w-0 break-words">{name}</span>
      {note}
    </label>
  );
}

function Chooser({ workbook }: { workbook: Workbook }): ReactElement {
  const { path, sheets } = workbook;
  const { askSheets } = useWorkspace();
  const [chosen, setChosen] = useState(firstShown(sheets));
  const { mutate } = useImport();
  function close(): void {
    askSheets(null);
  }
  function isChosen({ name }: SheetInfo): boolean {
    return chosen.includes(name);
  }
  function nameOf({ name }: SheetInfo): string {
    return name;
  }
  function submit(event: FormEvent): void {
    event.preventDefault();
    close();
    mutate({ path, sheets: sheets.filter(isChosen).map(nameOf) });
  }
  function toOption(sheet: SheetInfo): ReactElement {
    return (
      <SheetOption key={sheet.name} sheet={sheet} chosen={chosen} choose={setChosen} />
    );
  }
  const nothing = chosen.length === 0;
  return (
    <Dialog
      role="dialog"
      title={`Import from ${fileName(path)}`}
      detail="Choose the sheets to import. Each one becomes its own data."
      close={close}
    >
      <form className="flex min-h-0 flex-col gap-3" onSubmit={submit}>
        <div className="min-h-0 overflow-y-auto">{sheets.map(toOption)}</div>
        <div className="flex justify-end gap-2">
          <button type="button" className="button" onClick={close}>
            Cancel
          </button>
          <button type="submit" className="button button-primary" disabled={nothing}>
            Import
          </button>
        </div>
      </form>
    </Dialog>
  );
}

export function SheetChooser(): ReactElement | null {
  const { workbook } = useWorkspace();
  if (workbook === null) {
    return null;
  }
  return <Chooser key={workbook.path} workbook={workbook} />;
}
