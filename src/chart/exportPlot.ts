import type { DrawnChart } from "../workspace/sheets";
import { titleOf } from "./choices";
import { toFigure } from "./figure";
import { drawImage, toPicture, type ChartImage, type ImageFormat } from "./image";

export async function imageOf(
  { chart, spec, notes }: DrawnChart,
  format: ImageFormat,
): Promise<ChartImage | null> {
  const title = titleOf(spec);
  return drawImage(toPicture(toFigure(chart, spec), title, notes), title, format);
}
