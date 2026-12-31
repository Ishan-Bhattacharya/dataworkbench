import {
  useEffect,
  useRef,
  type CSSProperties,
  type KeyboardEvent,
  type MouseEvent,
  type ReactElement,
} from "react";

import { Check } from "lucide-react";

export interface Action {
  label: string;
  run: () => void;
  disabled?: boolean;
  checked?: boolean;
}

export interface Place {
  x: number;
  y: number;
}

const WIDTH = 160;
const ITEM_HEIGHT = 32;
const MARGIN = 16;
const STEPS: Partial<Record<string, number>> = { ArrowDown: 1, ArrowUp: -1 };

function MenuItem({
  action,
  close,
}: {
  action: Action;
  close: () => void;
}): ReactElement {
  const { label, run, disabled, checked } = action;
  function choose(): void {
    close();
    run();
  }
  function point({ currentTarget }: MouseEvent<HTMLButtonElement>): void {
    currentTarget.focus();
  }
  if (checked === undefined) {
    return (
      <button
        type="button"
        role="menuitem"
        className="menu-item"
        disabled={disabled}
        onMouseEnter={point}
        onClick={choose}
      >
        {label}
      </button>
    );
  }
  let mark: ReactElement | null = null;
  if (checked) {
    mark = <Check size={14} className="absolute left-2" />;
  }
  return (
    <button
      type="button"
      role="menuitemcheckbox"
      className="menu-item"
      aria-checked={checked}
      onMouseEnter={point}
      onClick={run}
    >
      {mark}
      {label}
    </button>
  );
}

export function Menu({
  label,
  groups,
  place,
  close,
}: {
  label: string;
  groups: Action[][];
  place?: Place;
  close: () => void;
}): ReactElement {
  const menu = useRef<HTMLDivElement>(null);
  function items(): HTMLButtonElement[] {
    return [
      ...(menu.current?.querySelectorAll<HTMLButtonElement>("button:enabled") ?? []),
    ];
  }
  function focusFirst(): void {
    items()[0]?.focus();
  }
  useEffect(focusFirst, []);
  function press(event: KeyboardEvent): void {
    if (event.key === "Escape" || event.key === "Tab") {
      event.preventDefault();
      close();
      return;
    }
    const step = STEPS[event.key];
    if (step === undefined) {
      return;
    }
    event.preventDefault();
    const all = items();
    const current = all.findIndex(isFocused);
    all[(current + step + all.length) % all.length]?.focus();
  }
  function leave(event: MouseEvent): void {
    event.preventDefault();
    close();
  }
  function toItem(action: Action): ReactElement {
    return <MenuItem key={action.label} action={action} close={close} />;
  }
  function toGroup(group: Action[], index: number): ReactElement {
    return (
      <div key={index} role="group" className="menu-group">
        {group.map(toItem)}
      </div>
    );
  }
  let position = "absolute top-full left-0 w-60";
  let style: CSSProperties = {};
  if (place !== undefined) {
    const height = groups.flat().length * ITEM_HEIGHT + MARGIN;
    position = "fixed";
    style = {
      width: WIDTH,
      left: Math.max(0, Math.min(place.x, window.innerWidth - WIDTH - MARGIN)),
      top: Math.max(0, Math.min(place.y, window.innerHeight - height)),
    };
  }
  return (
    <>
      <div
        className="fixed inset-0 z-40"
        data-testid="outside"
        onClick={leave}
        onContextMenu={leave}
      />
      <div
        ref={menu}
        role="menu"
        aria-label={label}
        tabIndex={-1}
        className={`${position} z-40 rounded-md border border-line bg-panel shadow-lg outline-none`}
        style={style}
        onKeyDown={press}
      >
        {groups.map(toGroup)}
      </div>
    </>
  );
}

function isFocused(element: HTMLElement): boolean {
  return element === document.activeElement;
}
