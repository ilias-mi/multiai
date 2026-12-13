/** Who worked on one turn: the coordinator at the top, and every agent run hanging off it. */
import { useEffect, useState } from 'react';
import { COORDINATOR, tint, type Item } from './api';
import { Icon } from './icons';
import { moodOf } from './mascot/mood';
import { Raccoon } from './mascot/Raccoon';
import { TeamMap } from './TeamMap';
import { Orb } from './Orb';
import type { Run, Turn, Usage } from './turns';

const WORDS = { running: 'Working', done: 'Done', failed: 'Failed', stopped: 'Stopped' };

const describe = (u: Usage) => {
  const cached = u.cached_tokens === undefined ? '' : ` (${u.cached_tokens.toLocaleString()} cached)`;
  return `${u.llm_calls} LLM ${u.llm_calls === 1 ? 'call' : 'calls'} · ${u.input_tokens.toLocaleString()} tokens in${cached} · ${u.output_tokens.toLocaleString()} out`;
};

const total = (all: Usage[]): Usage =>
  all.reduce(
    (sum, u) => ({
      llm_calls: sum.llm_calls + u.llm_calls,
      input_tokens: sum.input_tokens + u.input_tokens,
      output_tokens: sum.output_tokens + u.output_tokens,
      // Unknown for one run means unknown for the total.
      cached_tokens: sum.cached_tokens === undefined || u.cached_tokens === undefined ? undefined : sum.cached_tokens + u.cached_tokens,
    }),
    { llm_calls: 0, input_tokens: 0, output_tokens: 0, cached_tokens: 0 } as Usage,
  );

/** Re-renders while someone is working, so the timers tick. */
function useClock(running: boolean) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(timer);
  }, [running]);
  return now;
}

function Card({ run, now, debug }: { run: Run; now: number; debug: boolean }) {
  const seconds = run.started ? (Math.max(0, (run.ended ?? now) - run.started) / 1000).toFixed(1) : null;
  return (
    <div className="node" style={tint(run.agent)} data-status={run.status}>
      <div className="node-head">
        <Orb name={run.agent} />
        <strong>{run.agent}</strong>
        <span key={run.status} className="chip">{WORDS[run.status]}</span>
      </div>
      {run.task && <p className="muted">{run.task}</p>}
      {(seconds || run.skills.length > 0) && <small>{[seconds && `${seconds}s`, ...run.skills].filter(Boolean).join(' · ')}</small>}
      {debug && run.usage && <small>{describe(run.usage)}</small>}
      {run.calls.map((call) => (
        <details key={call.id}>
          <summary data-ok={call.ok}>
            {call.tool} {call.ok === null ? (run.status === 'running' ? '…' : '') : call.ok ? '✓' : '✗'}
          </summary>
          <pre>{call.args}</pre>
          {call.result !== null && <pre>{call.result}</pre>}
        </details>
      ))}
      {run.output && (
        <details>
          <summary>Result for the coordinator</summary>
          <pre>{run.output}</pre>
        </details>
      )}
      {run.error && <p className="error">{run.error}</p>}
    </div>
  );
}

interface Props {
  turn?: Turn;
  agents: Item[];
  debug: boolean;
  onClose: () => void;
}

export function Activity({ turn, agents, debug, onClose }: Props) {
  const runs = turn?.runs ?? [];
  const busy = runs.filter((r) => r.status === 'running');
  const now = useClock(busy.length > 0);
  const lead = runs.find((r) => r.agent === COORDINATOR);
  const others = runs.filter((r) => r !== lead);
  const used = runs.flatMap((r) => (r.usage ? [r.usage] : []));

  return (
    <aside className="side activity" aria-label="Agent activity">
      <div className="panel-head">
        <h2>Activity</h2>
        <span className="muted" role="status">
          {busy.length ? `${[...new Set(busy.map((r) => r.agent))].join(', ')} working` : turn ? `“${turn.question}”` : 'Team on standby'}
        </span>
        <button className="icon-button close" onClick={onClose} aria-label="Close activity">
          <Icon name="close" />
        </button>
      </div>
      <TeamMap agents={agents} runs={runs} mood={moodOf(turn)} />
      {debug && used.length > 0 && <p className="muted debug-total">Total: {describe(total(used))}</p>}
      {!runs.length && (
        <div className="nap">
          <Raccoon mood="sleepy" />
          <p className="muted">Ask something and you will see here who does what.</p>
        </div>
      )}
      {lead && <Card run={lead} now={now} debug={debug} />}
      <ul className={lead ? 'tree' : 'plain'}>
        {others.map((r) => (
          <li key={r.invocation}>
            <Card run={r} now={now} debug={debug} />
          </li>
        ))}
      </ul>
    </aside>
  );
}
