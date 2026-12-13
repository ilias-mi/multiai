/**
 * The mascot: a software engineer. All of its artwork lives here;
 * `public/raccoon.svg` is the idle portrait as a favicon.
 */
import type { SVGProps } from 'react';
import { useTheme } from '../themes/ThemeProvider';
import type { Mood } from './mood';
import './mascot.css';

const INK = '#171927';
const FUR = '#a7adc4';
const DARK = '#414663';
const LIGHT = '#f3f5ff';
const FRAME = '#050507';
const HOODIE = '#4858c8';

const line = (d: string, color = INK, width = 2.8) => (
  <path d={d} fill="none" stroke={color} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" />
);

const open = (dy = 0) => (
  <g className="eyes">
    {[35, 65].map((x) => (
      <g key={x}>
        <circle cx={x} cy={45} r={6.5} fill="#fff" />
        <circle className="pupil" cx={x} cy={45.5 + dy} r={4} fill={INK} />
        <circle cx={x + 1.6} cy={43.8 + dy} r={1.4} fill="#fff" />
      </g>
    ))}
  </g>
);

const EYES: Record<Mood, React.ReactNode> = {
  idle: open(),
  thinking: open(-2.2),
  working: open(1.2),
  happy: line('M29 47q6-8 12 0 M59 47q6-8 12 0', LIGHT, 3.2),
  oops: line('M31 41l8 8m0-8-8 8 M61 41l8 8m0-8-8 8', LIGHT, 3.2),
  sleepy: line('M29 45q6 5 12 0 M59 45q6 5 12 0', LIGHT, 3.2),
};

const MOUTH: Record<Mood, React.ReactNode> = {
  idle: line('M43 64q7 6 14 0'),
  thinking: line('M46 66h9'),
  // Tongue out, concentrating.
  working: (
    <>
      <path d="M50 65v3q3.5 4 7 0v-3z" fill="#ff8fa3" />
      {line('M43 65h14')}
    </>
  ),
  happy: <path d="M41 63q9 14 18 0z" fill={INK} />,
  oops: <circle cx={50} cy={67} r={3.2} fill={INK} />,
  sleepy: line('M47 66h6'),
};

interface Props extends SVGProps<SVGSVGElement> {
  mood?: Mood;
  /** Head only, for small sizes. */
  portrait?: boolean;
  /** Read out to screen readers. Without it the raccoon is decoration. */
  label?: string;
}

export function Raccoon({ mood = 'idle', portrait, label, className = '', ...props }: Props) {
  const { outfit } = useTheme().theme;
  return (
    <svg
      viewBox={portrait ? '4 -4 92 92' : '0 0 100 101'}
      className={`raccoon ${portrait ? 'portrait' : ''} ${className}`}
      data-mood={mood}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={!label}
      {...props}
    >
      <g className="head">
        <path d="M11 101c1-21 17-32 39-32s38 11 39 32z" fill={HOODIE} />
        {/* ears */}
        <path d="M19 34 16 7q15 1 26 12z M81 34 84 7q-15 1-26 12z" fill={FUR} stroke={DARK} strokeWidth={3} strokeLinejoin="round" />
        <path d="M22 25 21 13q8 1 13 7z M78 25l1-12q-8 1-13 7z" fill={DARK} />
        {/* face */}
        <path d="M50 14c22 0 34 13 35 30l8 11-11 2c-6 11-18 17-32 17S24 68 18 57L7 55l8-11c1-17 13-30 35-30z" fill={FUR} />
        <path d="M46 17h8l-1 22h-6z" fill={DARK} />
        {line('M25 33q9-7 20-1 M75 33q-9-7-20-1', LIGHT, 4.5)}
        <path d="M16 50c3-14 18-19 29-11q5 3 10 0c11-8 26-3 29 11-6 11-19 12-29 4q-5-5-10 0c-10 8-23 7-29-4z" fill={DARK} />
        <ellipse cx={50} cy={62} rx={17} ry={11.5} fill={LIGHT} />
        {EYES[mood]}
        <path d="M44 55q6-3.500 12 0-1 5-6 6.500-5-1.500-6-6.500z" fill={INK} />
        {MOUTH[mood]}
        {/* glasses */}
        <g fill="none" stroke={FRAME} strokeWidth={3} strokeLinecap="round">
          <rect x={24.500} y={36} width={21} height={18} rx={8} />
          <rect x={54.500} y={36} width={21} height={18} rx={8} />
          <path d="M45.500 43q4.500-3 9 0 M24.500 43l-8-2 M75.500 43l8-2" />
        </g>
        {/* hood strings and print */}
        {line('M37 72q13 10 26 0', '#33409c', 4)}
        {!portrait && (
          <text x={50} y={92} fontSize={10} fontWeight={800} fontFamily="monospace" textAnchor="middle" fill={LIGHT}>
            {'</>'}
          </text>
        )}
        {outfit}
      </g>
      {mood === 'sleepy' && (
        <text className="zzz" x={82} y={16} fontSize={18} fontWeight={700} fill={LIGHT}>
          z
        </text>
      )}
    </svg>
  );
}
