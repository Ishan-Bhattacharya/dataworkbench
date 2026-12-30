import type { ReactElement } from "react";

import { reportFailure, useExportImage } from "../engine/queries";
import type { DrawnChart } from "../workspace/store";
import { titleOf } from "./choices";
import { toFigure } from "./figure";
import { drawImage, toPicture, type ImageFormat } from "./image";

export function ImageButtons({ drawn }: { drawn: DrawnChart }): ReactElement {
  const { mutate, isPending } = useExportImage(drawn.target);
  async function write(format: ImageFormat): Promise<void> {
    const title = titleOf(drawn.spec);
    const picture = toPicture(toFigure(drawn.chart, drawn.spec), title, drawn.notes);
    const image = await drawImage(picture, title, format);
    if (image !== null) {
      mutate(image);
    }
  }
  function savePng(): void {
    write("png").catch(reportFailure);
  }
  function saveSvg(): void {
    write("svg").catch(reportFailure);
  }
  return (
    <div role="group" aria-label="Export image" className="flex gap-2">
      <button type="button" className="button" disabled={isPending} onClick={savePng}>
        Export PNG
      </button>
      <button type="button" className="button" disabled={isPending} onClick={saveSvg}>
        Export SVG
      </button>
    </div>
  );
}
