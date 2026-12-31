import { PanelBottom, SquareArrowOutUpRight } from "lucide-react";
import type { ReactElement } from "react";

import { toSpec } from "../chart/choices";
import type { DatasetSummary } from "../engine/contracts";
import { useAnyPage } from "../engine/queries";
import { useWorkspace } from "./store";
import { useView } from "./view";

export function MovePlot({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const { kind, chart, column, movePlotOut, movePlotDown } = useWorkspace();
  const { data } = useAnyPage(useView(dataset));
  const spec = toSpec(chart, data?.columns ?? [], column);
  function moveOut(): void {
    if (spec !== null) {
      movePlotOut(spec);
    }
  }
  function moveDown(): void {
    movePlotDown(spec);
  }
  if (kind === "plot") {
    return (
      <button type="button" className="ribbon-button" onClick={moveDown}>
        <PanelBottom size={20} strokeWidth={1.5} />
        Move to bottom panel
      </button>
    );
  }
  const nothing = spec === null;
  return (
    <button
      type="button"
      className="ribbon-button"
      disabled={nothing}
      onClick={moveOut}
    >
      <SquareArrowOutUpRight size={20} strokeWidth={1.5} />
      Move to own sheet
    </button>
  );
}
