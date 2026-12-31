import { useEffect, useState } from "react";

const SETTLE_MS = 200;

export function useSettled(key: string): boolean {
  const [settled, setSettled] = useState("");
  function wait(): () => void {
    function settle(): void {
      setSettled(key);
    }
    const timer = window.setTimeout(settle, SETTLE_MS);
    function cancel(): void {
      window.clearTimeout(timer);
    }
    return cancel;
  }
  useEffect(wait, [key]);
  return settled === key;
}
