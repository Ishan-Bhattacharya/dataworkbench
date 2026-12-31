import {
  ChartColumn,
  ChartColumnBig,
  ChartLine,
  ChartScatter,
  Columns3,
  CopyPlus,
  Filter,
  FlaskConical,
  Grid3x3,
  Monitor,
  Moon,
  PaintBucket,
  Rows3,
  Save,
  Sheet,
  SquareDot,
  Sun,
  ArrowUpDown,
  Type,
  type LucideIcon,
} from "lucide-react";

import type { ChartKind } from "../engine/contracts";
import type { ThemeChoice } from "../theme";
import type { Tool } from "./sheets";
import type { RibbonTab } from "./store";

export type RibbonTool = { label: string; Icon: LucideIcon } & (
  { tool: Tool } | { plot: ChartKind }
);

export interface ToolGroup {
  name: string;
  tools: RibbonTool[];
}

export const TABS: { value: RibbonTab; label: string }[] = [
  { value: "data", label: "Data" },
  { value: "plot", label: "Plot" },
  { value: "transform", label: "Transform" },
  { value: "settings", label: "Settings" },
];

export const THEMES: { value: ThemeChoice; label: string; Icon: LucideIcon }[] = [
  { value: "dark", label: "Dark", Icon: Moon },
  { value: "light", label: "Light", Icon: Sun },
  { value: "system", label: "Match system", Icon: Monitor },
];

export const RIBBONS: Record<Exclude<RibbonTab, "settings">, ToolGroup[]> = {
  data: [
    {
      name: "View",
      tools: [
        { tool: "filter", label: "Filter", Icon: Filter },
        { tool: "sort", label: "Sort", Icon: ArrowUpDown },
      ],
    },
    {
      name: "Describe",
      tools: [
        { tool: "cell", label: "Cell", Icon: SquareDot },
        { tool: "column", label: "Column", Icon: Columns3 },
        { tool: "dataset", label: "Dataset", Icon: Sheet },
      ],
    },
    {
      name: "Compare",
      tools: [
        { tool: "correlation", label: "Correlation", Icon: Grid3x3 },
        { tool: "tests", label: "Tests", Icon: FlaskConical },
      ],
    },
    {
      name: "Keep",
      tools: [{ tool: "saveAs", label: "Save as data", Icon: CopyPlus }],
    },
  ],
  plot: [
    {
      name: "Type",
      tools: [
        { plot: "bar", label: "Bar", Icon: ChartColumn },
        { plot: "line", label: "Line", Icon: ChartLine },
        { plot: "scatter", label: "Scatter", Icon: ChartScatter },
        { plot: "histogram", label: "Histogram", Icon: ChartColumnBig },
      ],
    },
    { name: "Keep", tools: [{ tool: "savePlot", label: "Save plot", Icon: Save }] },
  ],
  transform: [
    {
      name: "Clean",
      tools: [
        { tool: "fill", label: "Fill blanks", Icon: PaintBucket },
        { tool: "duplicates", label: "Remove duplicates", Icon: Rows3 },
        { tool: "type", label: "Change type", Icon: Type },
      ],
    },
  ],
};
