import type { ReactElement } from "react";
import { Separator } from "react-resizable-panels";

export const GRAB_AREA = { coarse: 24, fine: 14 };

export function Divider({
  label,
  side,
}: {
  label: string;
  side: "left" | "right" | "bottom";
}): ReactElement {
  return (
    <Separator
      aria-label={label}
      title="Drag to resize, double-click to reset"
      className={`divider divider-${side}`}
    >
      <span className="divider-grip" />
    </Separator>
  );
}
