import { useState } from "react";

import { useWorkspace } from "./store";

export function useDraft(
  name: string,
  initial: string,
): [string, (value: string) => void] {
  const { draft, setDraft } = useWorkspace();
  const [value, setValue] = useState(draft[name] ?? initial);
  function update(next: string): void {
    setValue(next);
    setDraft({ ...draft, [name]: next });
  }
  return [value, update];
}
