/**
 * Which theme is on: the one picked in this browser, else the server's default (`MULTIAI_THEME`).
 * The pick is a per-browser preference, so the server does not know about it.
 */
import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react';
import { THEMES } from '.';

const CHOICE = 'multiai.theme-choice';
const DEFAULT = 'multiai.theme-default'; // Remembered, so that a reload does not flash another theme.

const Context = createContext({ theme: THEMES[0], choose: (_id: string) => {}, setDefault: (_id: string) => {} });

export const useTheme = () => useContext(Context);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [chosen, setChosen] = useState(() => localStorage.getItem(CHOICE));
  const [fallback, setFallback] = useState(() => localStorage.getItem(DEFAULT));
  const theme = THEMES.find((t) => t.id === (chosen ?? fallback)) ?? THEMES[0];

  // Only a real pick is stored, so that a new default reaches everyone who never picked.
  const choose = (id: string) => {
    localStorage.setItem(CHOICE, id);
    setChosen(id);
  };
  const setDefault = (id: string) => {
    localStorage.setItem(DEFAULT, id);
    setFallback(id);
  };

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme.id;
  }, [theme]);

  return (
    <Context.Provider value={{ theme, choose, setDefault }}>
      {children}
      {theme.Scene && <theme.Scene />}
    </Context.Provider>
  );
}
