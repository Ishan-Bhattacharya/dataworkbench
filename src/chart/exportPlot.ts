import type { Palette } from "../theme";
import type { DrawnChart } from "../workspace/sheets";
import { titleOf } from "./choices";
import { toFigure } from "./figure";
import { drawImage, toPicture, type ChartImage, type ImageFormat } from "./image";

export async function imageOf(
  { chart, spec, notes }: DrawnChart,
  format: ImageFormat,
  palette: Palette,
): Promise<ChartImage | null> {
  const title = titleOf(spec);
  const figure = toFigure(chart, spec, palette);
  return drawImage(toPicture(figure, title, notes, palette.panel), title, format);
}
