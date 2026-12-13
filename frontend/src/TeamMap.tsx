/** Every agent there is, around the coordinator, showing which of them a turn used. */
import { useId } from 'react';
import { COORDINATOR, tint, type Item } from './api';
import type { Mood } from './mascot/mood';
import { Raccoon } from './mascot/Raccoon';
import type { Run, Status } from './turns';

type State = Status | 'idle' | 'off';

const SIZE = 300;
const MID = SIZE / 2;
const RING = 100;

/** An agent can run several times in one turn: the most noteworthy status wins. */
const stateOf = (runs: Run[]): State | undefined =>
  (['running', 'failed', 'done', 'stopped'] as const).find((s) => runs.some((r) => r.status === s));

const short = (name: string, max: number) => (name.length > max ? `${name.slice(0, max - 1)}…` : name);

interface NodeProps {
  name: string;
  x: number;
  y: number;
  r: number;
  state: State;
  count: number;
  mood?: Mood; // Only the coordinator has a face.
  letters?: number; // How much of the name fits.
}

function Node({ name, x, y, r, state, count, mood, letters = 14 }: NodeProps) {
  const clip = useId();
  return (
    <g className="map-node" data-state={state} style={tint(name)} transform={`translate(${x} ${y})`}>
      <title>{`${name}: ${state === 'off' ? 'disabled' : state === 'idle' ? 'not used' : state}`}</title>
      {state === 'running' && <circle className="halo" r={r} />}
      <circle className="dot" r={r} />
      {mood ? (
        // Trimmed to the circle. It sits low, so that the hoodie meets the rim and the ears stay inside.
        <g clipPath={`url(#${clip})`}>
          <clipPath id={clip}>
            <circle r={r - 0.75} />
          </clipPath>
          <Raccoon portrait mood={mood} x={-r * 0.92} y={-r * 0.84} width={r * 1.84} height={r * 1.84} />
        </g>
      ) : (
        <text className="initial" dy="0.35em">
          {name[0]?.toUpperCase()}
        </text>
      )}
      <text className="name" y={r + 13}>
        {short(name, letters)}
      </text>
      {count > 1 && (
        <text className="count" x={r} y={-r + 4}>
          ×{count}
        </text>
      )}
    </g>
  );
}

export function TeamMap({ agents, runs, mood }: { agents: Item[]; runs: Run[]; mood: Mood }) {
  // A Studio draft, or an agent deleted since, is only known from its runs.
  const names = [...new Set([...agents.map((a) => a.name), ...runs.map((r) => r.agent)])].filter((n) => n !== COORDINATOR && n !== 'compaction'); // Not one of the team.
  const runsOf = (name: string) => runs.filter((r) => r.agent === name);
  const used = names.filter((n) => runsOf(n).length > 0).length;
  const lead = runsOf(COORDINATOR);
  const radius = Math.max(9, Math.min(19, 190 / Math.max(names.length, 1)));
  // Neighbours on the ring get closer as the team grows. A letter is about 7 units wide.
  const letters = Math.max(5, Math.min(14, Math.floor((2 * RING * Math.sin(Math.PI / Math.max(names.length, 2))) / 7)));
  const nodes = names.map((name, i) => {
    const angle = (i / names.length) * 2 * Math.PI - Math.PI / 2;
    const own = runsOf(name);
    const off = agents.some((a) => a.name === name && !a.enabled);
    return {
      name,
      x: MID + RING * Math.cos(angle),
      y: MID + RING * Math.sin(angle),
      state: stateOf(own) ?? (off ? ('off' as const) : ('idle' as const)),
      count: own.length,
    };
  });

  return (
    <figure className="team-map">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={`${used} of ${names.length} agents used`}>
        <circle className="orbit" cx={MID} cy={MID} r={RING} />
        {nodes.map((n) => (
          // Only the coordinator delegates, so a direct chat has no links.
          <line key={n.name} className="link" data-state={lead.length ? n.state : 'idle'} style={tint(n.name)} x1={MID} y1={MID} x2={n.x} y2={n.y} />
        ))}
        <Node name={COORDINATOR} x={MID} y={MID} r={28} mood={mood} state={stateOf(lead) ?? 'idle'} count={lead.length} />
        {nodes.map((n) => (
          <Node key={n.name} {...n} r={radius} letters={letters} />
        ))}
      </svg>
      <figcaption className="muted">
        {used} of {names.length} {names.length === 1 ? 'agent' : 'agents'} used
      </figcaption>
    </figure>
  );
}
