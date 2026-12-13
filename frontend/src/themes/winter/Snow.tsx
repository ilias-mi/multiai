/** Falling snow, and a drift along the bottom edge. */
const between = (min: number, max: number) => min + Math.random() * (max - min);

// Made once, so a re-render does not move the flakes.
const FLAKES = Array.from({ length: 90 }, () => {
  const size = between(2, 7);
  const seconds = between(45, 70) / size; // Big flakes are nearer, so they fall faster.
  return {
    left: `${between(0, 100)}%`,
    width: size,
    height: size,
    opacity: between(0.35, 0.9),
    animationDuration: `${seconds}s`,
    animationDelay: `${-between(0, seconds)}s`, // Already falling when the theme is switched on.
    '--drift': `${between(-60, 60)}px`,
  } as React.CSSProperties;
});

export function Snow() {
  return (
    <div className="snow" aria-hidden="true">
      {FLAKES.map((style, i) => (
        <i key={i} style={style} />
      ))}
      <svg className="drift" viewBox="0 0 1200 30" preserveAspectRatio="none">
        <path d="M0 30V18Q90 4 190 17T400 15Q520 2 650 18T880 16Q990 5 1080 17T1200 13V30z" />
      </svg>
    </div>
  );
}
