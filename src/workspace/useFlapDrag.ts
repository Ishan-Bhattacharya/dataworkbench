import { useRef, type KeyboardEvent, type PointerEvent } from "react";
import { flushSync } from "react-dom";

import { useWorkspace } from "./store";

const SLACK = 5;
const STEPS: Partial<Record<string, number>> = { PageUp: -1, PageDown: 1 };

interface Held {
  id: string;
  from: number;
  moving: boolean;
}

interface FlapDrag {
  onPointerDown: (event: PointerEvent<HTMLElement>) => void;
  onPointerMove: (event: PointerEvent<HTMLElement>) => void;
  onPointerUp: () => void;
  onPointerCancel: () => void;
  onKeyDown: (event: KeyboardEvent<HTMLElement>) => void;
}

function sheetAt(target: EventTarget): string | undefined {
  if (target instanceof Element) {
    return target.closest<HTMLElement>("[data-sheet]")?.dataset["sheet"];
  }
  return undefined;
}

function placeFor(row: HTMLElement, id: string, x: number): number {
  function isBefore(flap: HTMLElement): boolean {
    const { left, width } = flap.getBoundingClientRect();
    return flap.dataset["sheet"] !== id && left + width / 2 < x;
  }
  const flaps = row.querySelectorAll<HTMLElement>("[data-sheet]");
  return [...flaps].filter(isBefore).length;
}

export function useFlapDrag(): FlapDrag {
  const { sheets, move } = useWorkspace();
  const held = useRef<Held | null>(null);
  function letGo(): void {
    held.current = null;
  }
  return {
    onPointerDown({ button, target, clientX }) {
      const id = sheetAt(target);
      if (button === 0 && id !== undefined) {
        held.current = { id, from: clientX, moving: false };
      }
    },
    onPointerMove({ currentTarget, pointerId, clientX }) {
      const { current } = held;
      if (current === null) {
        return;
      }
      if (!current.moving && Math.abs(clientX - current.from) < SLACK) {
        return;
      }
      if (!current.moving) {
        current.moving = true;
        currentTarget.setPointerCapture(pointerId);
      }
      move(current.id, placeFor(currentTarget, current.id, clientX));
    },
    onPointerUp: letGo,
    onPointerCancel: letGo,
    onKeyDown(event) {
      const step = STEPS[event.key];
      const id = sheetAt(event.target);
      if (step === undefined || id === undefined || !event.ctrlKey || !event.shiftKey) {
        return;
      }
      event.preventDefault();
      function shift(): void {
        move(id ?? "", sheets.indexOf(id ?? "") + (step ?? 0));
      }
      flushSync(shift);
      if (event.target instanceof HTMLElement) {
        event.target.focus();
      }
    },
  };
}
