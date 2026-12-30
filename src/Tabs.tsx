import type { ReactElement, ReactNode } from "react";

interface Tab<Value> {
  value: Value;
  label: string;
}

export function Tabs<Value extends string>({
  label,
  tabs,
  selected,
  onSelect,
  children,
}: {
  label: string;
  tabs: Tab<Value>[];
  selected: Value;
  onSelect: (value: Value) => void;
  children: ReactNode;
}): ReactElement {
  function toTab({ value, label: text }: Tab<Value>): ReactElement {
    function select(): void {
      onSelect(value);
    }
    const active = value === selected;
    return (
      <button
        key={value}
        type="button"
        role="tab"
        className="tab"
        aria-selected={active}
        onClick={select}
      >
        {text}
      </button>
    );
  }
  return (
    <div className="flex h-full flex-col bg-panel">
      <div role="tablist" aria-label={label} className="flex border-b border-line px-2">
        {tabs.map(toTab)}
      </div>
      <div role="tabpanel" aria-label={label} className="min-h-0 flex-1">
        {children}
      </div>
    </div>
  );
}
