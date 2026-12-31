import type { ReactElement } from "react";

import type { ColumnInfo, Measure } from "../engine/contracts";
import type { Shown } from "../engine/queries";
import { named, SelectField, type Choice } from "../fields";
import { useWorkspace } from "../workspace/store";
import { MEASURES, optionsFor, toSpec, usesMeasure } from "./choices";

const NO_COLOR = { value: "", label: "Nothing" };

function toMeasure([value, label]: [string, string]): Choice {
  return { value, label };
}

const MEASURE_CHOICES = Object.entries(MEASURES).map(toMeasure);

function toChoice({ name }: ColumnInfo): Choice {
  return named(name);
}

export function ChartSettings({ columns }: Shown): ReactElement {
  const { chart, choose, column } = useWorkspace();
  const spec = toSpec(chart, columns, column);
  const options = optionsFor(chart.kind, columns);
  const { x = "", color = "" } = spec ?? {};
  function chooseMeasure(measure: string): void {
    choose({ measure: measure as Measure });
  }
  function chooseX(next: string): void {
    choose({ x: next });
  }
  function chooseY(y: string): void {
    choose({ y });
  }
  function chooseColor(next: string): void {
    choose({ color: next });
  }
  let measure: ReactElement | null = null;
  if (usesMeasure(chart.kind)) {
    measure = (
      <SelectField
        label="Show"
        value={chart.measure}
        onChange={chooseMeasure}
        choices={MEASURE_CHOICES}
      />
    );
  }
  let y: ReactElement | null = null;
  if (spec?.y !== undefined) {
    y = (
      <SelectField
        label="Y axis"
        value={spec.y}
        onChange={chooseY}
        choices={options.y.map(toChoice)}
      />
    );
  }
  return (
    <form aria-label="Plot choices" className="space-y-3">
      <SelectField
        label="X axis"
        value={x}
        onChange={chooseX}
        choices={options.x.map(toChoice)}
      />
      {measure}
      {y}
      <SelectField
        label="Colour by"
        value={color}
        onChange={chooseColor}
        choices={[NO_COLOR, ...options.color.map(toChoice)]}
      />
    </form>
  );
}
