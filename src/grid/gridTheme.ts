import type { Theme } from "@glideapps/glide-data-grid";

import type { Palette } from "../theme";

export interface GridTheme {
  base: Partial<Theme>;
  blank: Partial<Theme>;
  highlight: Partial<Theme>;
}

export function toGridTheme(palette: Palette): GridTheme {
  const { panel, raised, hovered, line, ink, muted, faint, accent } = palette;
  const { warn, blank, highlight } = palette;
  return {
    base: {
      accentColor: accent,
      accentLight: `${accent}26`,
      textDark: ink,
      textMedium: muted,
      textLight: faint,
      textHeader: ink,
      textHeaderSelected: "#ffffff",
      bgIconHeader: muted,
      fgIconHeader: panel,
      bgCell: panel,
      bgCellMedium: raised,
      bgHeader: raised,
      bgHeaderHasFocus: hovered,
      bgHeaderHovered: hovered,
      borderColor: line,
      horizontalBorderColor: line,
      fontFamily: "Inter, system-ui, sans-serif",
    },
    blank: { bgCell: blank, textDark: warn },
    highlight: { bgCell: highlight, bgCellMedium: highlight, textLight: ink },
  };
}
