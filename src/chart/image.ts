import { chooseFile, type Destination } from "../saveFile";
import { escapeHtml, type Figure } from "./figure";

export type ImageFormat = "png" | "svg";

export interface ChartImage extends Destination {
  image: string;
}

const SIZE = { width: 1200, height: 700 };
const SHARPNESS = 2;
const TITLE_HEIGHT = 72;
const NOTE_HEIGHT = 18;

export function toPicture(
  { data, layout }: Figure,
  title: string,
  notes: string[],
  background: string,
): Figure {
  return {
    data,
    layout: {
      ...layout,
      ...SIZE,
      paper_bgcolor: background,
      plot_bgcolor: background,
      margin: { ...layout.margin, t: TITLE_HEIGHT + NOTE_HEIGHT * notes.length, r: 24 },
      title: {
        text: escapeHtml(title),
        subtitle: { text: notes.map(escapeHtml).join("<br>") },
        x: 0.02,
        y: 0.97,
        yanchor: "top",
      },
    },
  };
}

function encode(picture: string, format: ImageFormat): string {
  if (format === "png") {
    return picture;
  }
  return btoa(toBinary(picture));
}

function toBinary(text: string): string {
  let binary = "";
  for (const byte of new TextEncoder().encode(text)) {
    binary += String.fromCharCode(byte);
  }
  return binary;
}

export async function drawImage(
  picture: Figure,
  title: string,
  format: ImageFormat,
): Promise<ChartImage | null> {
  const destination = await chooseFile(title, format);
  if (destination === null) {
    return null;
  }
  const { default: Plotly } = await import("plotly.js-basic-dist-min");
  const drawn = await Plotly.toImage(picture, {
    ...SIZE,
    format,
    scale: SHARPNESS,
    imageDataOnly: true,
  });
  return { ...destination, image: encode(drawn, format) };
}
