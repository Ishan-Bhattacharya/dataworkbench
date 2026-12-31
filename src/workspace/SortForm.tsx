import { ArrowDown, ArrowUp } from "lucide-react";
import type { ReactElement } from "react";

import type { ColumnInfo } from "../engine/contracts";
import { named, SelectField, type Choice } from "../fields";
import { useWorkspace } from "./store";

function toChoice({ name }: ColumnInfo): Choice {
  return named(name);
}

function SortButton({
  column,
  descending,
}: {
  column: string;
  descending: boolean;
}): ReactElement {
  const { sort, setSort } = useWorkspace();
  const active = sort[0]?.column === column && sort[0].descending === descending;
  function toggle(): void {
    if (active) {
      setSort([]);
      return;
    }
    setSort([{ column, descending }]);
  }
  let icon = <ArrowUp size={14} />;
  let label = "Ascending";
  if (descending) {
    icon = <ArrowDown size={14} />;
    label = "Descending";
  }
  let style = "button flex-1 justify-center";
  if (active) {
    style += " button-primary";
  }
  return (
    <button type="button" className={style} aria-pressed={active} onClick={toggle}>
      {icon}
      {label}
    </button>
  );
}

export function SortForm({ columns }: { columns: ColumnInfo[] }): ReactElement {
  const { column: selected, sort, selectColumn } = useWorkspace();
  const column = selected ?? sort[0]?.column ?? columns[0]?.name ?? "";
  return (
    <div className="space-y-3">
      <SelectField
        label="Column"
        value={column}
        onChange={selectColumn}
        choices={columns.map(toChoice)}
      />
      <div className="flex gap-2" role="group" aria-label="Order">
        <SortButton column={column} descending={false} />
        <SortButton column={column} descending />
      </div>
    </div>
  );
}
