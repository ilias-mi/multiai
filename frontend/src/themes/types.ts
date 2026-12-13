import type { ComponentType, ReactNode } from 'react';

/** A look for the app. Colours go in the theme's stylesheet, under `:root[data-theme=<id>]`. */
export interface Theme {
  id: string;
  label: string;
  /** Drawn over the whole app. It must not take clicks. */
  Scene?: ComponentType;
  /** SVG drawn on the mascot's head, in its 100×100 view box. */
  outfit?: ReactNode;
}
