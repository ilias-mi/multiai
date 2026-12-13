/** How the mascot feels about what the app is doing. The only place that decides it. */
import type { Turn } from '../turns';

export type Mood = 'idle' | 'thinking' | 'working' | 'happy' | 'oops' | 'sleepy';

export function moodOf(turn?: Turn): Mood {
  if (!turn) return 'idle';
  // Delegations are under way once anyone besides the first run is busy.
  if (turn.running) return turn.runs.slice(1).some((r) => r.status === 'running') ? 'working' : 'thinking';
  if (turn.error || turn.runs.some((r) => r.status === 'failed')) return 'oops';
  return turn.runs.some((r) => r.status === 'stopped') ? 'sleepy' : 'happy';
}
