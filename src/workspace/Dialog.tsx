import {
  useEffect,
  useRef,
  type KeyboardEvent,
  type ReactElement,
  type ReactNode,
} from "react";

const CONTROLS = "button:enabled, input:enabled";

export function Dialog({
  role,
  title,
  detail,
  close,
  children,
}: {
  role: "dialog" | "alertdialog";
  title: string;
  detail: string;
  close: () => void;
  children: ReactNode;
}): ReactElement {
  const box = useRef<HTMLDivElement>(null);
  function controls(): HTMLElement[] {
    return [...(box.current?.querySelectorAll<HTMLElement>(CONTROLS) ?? [])];
  }
  function focusFirst(): void {
    controls()[0]?.focus();
  }
  useEffect(focusFirst, []);
  function press(event: KeyboardEvent): void {
    if (event.key === "Escape") {
      close();
    }
    if (event.key !== "Tab") {
      return;
    }
    const all = controls();
    let [edge, other] = [all.at(-1), all[0]];
    if (event.shiftKey) {
      [edge, other] = [other, edge];
    }
    if (document.activeElement === edge) {
      event.preventDefault();
      other?.focus();
    }
  }
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div
        ref={box}
        role={role}
        aria-modal="true"
        aria-labelledby="dialog-title"
        aria-describedby="dialog-detail"
        className="flex max-h-full w-96 max-w-full flex-col gap-3 rounded-md border border-line bg-panel p-4 shadow-lg"
        onKeyDown={press}
      >
        <h2 id="dialog-title" className="font-semibold break-words">
          {title}
        </h2>
        <p id="dialog-detail" className="text-muted">
          {detail}
        </p>
        {children}
      </div>
    </div>
  );
}
