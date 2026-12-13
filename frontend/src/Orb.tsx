import { COORDINATOR, tint } from './api';
import { Raccoon } from './mascot/Raccoon';

/** An agent's badge. The coordinator is the raccoon. */
export const Orb = ({ name }: { name: string }) => (
  <span className={name === COORDINATOR ? 'orb mascot' : 'orb'} style={tint(name)} aria-hidden="true">
    {name === COORDINATOR ? <Raccoon portrait /> : name[0]?.toUpperCase()}
  </span>
);
