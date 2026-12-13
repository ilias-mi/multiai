import type { Theme } from '../types';
import { Snow } from './Snow';
import './winter.css';

/** A bobble hat and a scarf. */
const outfit = (
  <g>
    <path d="M25 29C25-3 75-3 75 29z" fill="#2f9e6e" />
    <rect x={21} y={22} width={58} height={10} rx={5} fill="#f4f8ff" />
    <circle cx={50} cy={5} r={7} fill="#f4f8ff" />
    <path d="M29 69q21 11 42 0l1 6q-22 12-44 0z" fill="#2f9e6e" />
    <path d="M30 74l-5 8 7 3 5-8z" fill="#24805a" />
  </g>
);

export const winter: Theme = { id: 'winter', label: 'Winter', Scene: Snow, outfit };
