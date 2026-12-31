import type { ReactElement } from "react";

import { ChartResult } from "../chart/ChartResult";
import { CorrelationResult } from "../chart/CorrelationPanel";
import type { DatasetSummary } from "../engine/contracts";
import { useAnyPage, type Shown } from "../engine/queries";
import { TestAnswer } from "../inference/TestPanel";
import { useWorkspace } from "./store";
import { useView } from "./view";

function Content(shown: Shown): ReactElement {
  const { result } = useWorkspace();
  switch (result) {
    case "chart":
      return <ChartResult {...shown} />;
    case "correlation":
      return <CorrelationResult view={shown.view} />;
    case "tests":
      return <TestAnswer {...shown} />;
  }
}

export function BottomPanel({ dataset }: { dataset: DatasetSummary }): ReactElement {
  const view = useView(dataset);
  const { data } = useAnyPage(view);
  let content: ReactElement | null = null;
  if (data !== undefined) {
    content = <Content view={view} columns={data.columns} />;
  }
  return (
    <section aria-label="Bottom panel" className="h-full bg-panel p-3">
      {content}
    </section>
  );
}
