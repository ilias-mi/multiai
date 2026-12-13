import { THEMES } from '.';
import { useTheme } from './ThemeProvider';

export function ThemePicker() {
  const { theme, choose } = useTheme();
  return (
    <label className="theme-picker">
      Theme
      <select value={theme.id} onChange={(e) => choose(e.target.value)}>
        {THEMES.map((t) => (
          <option key={t.id} value={t.id}>
            {t.label}
          </option>
        ))}
      </select>
    </label>
  );
}
