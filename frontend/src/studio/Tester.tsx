import { useState } from 'react';
import { api, COORDINATOR, tint, type AppState, type Kind } from '../api';
import { Activity } from '../Activity';
import { Raccoon } from '../mascot/Raccoon';
import { Thread } from '../Thread';
import { asHistory, useTurns, type Chat, type Turn } from '../turns';
import { json, parseJson, toItem, type Form } from './form';

interface Props {
  kind: Kind;
  form: Form;
  state: AppState;
  agent?: string; // Which agent tries a skill, tool or server at first. Empty: a test agent.
  via?: 'direct' | 'team'; // Who is talked to at first.
  chat?: Chat; // For a parent that needs the conversation too.
}

/** Try the draft as it is in the form, without saving it. */
export function Tester({ kind, form, state, chat: shared, ...initial }: Props) {
  const own = useTurns();
  const chat = shared ?? own;
  const [via, setVia] = useState(initial.via ?? 'direct');
  const [agent, setAgent] = useState(initial.agent ?? '');
  const [inspected, setInspected] = useState<string | null>(null);
  const [problem, setProblem] = useState('');
  const turn: Turn | undefined = chat.turns.find((t) => t.id === inspected);

  function send(message: string) {
    try {
      const draft = toItem(kind, form);
      setProblem('');
      void chat.send(message, '/api/studio/test', {
        kind,
        draft,
        message,
        history: asHistory(chat.turns).slice(-100),
        via,
        agent: kind === 'agents' || !agent ? null : agent,
      });
    } catch (error) {
      setProblem((error as Error).message);
    }
  }

  return (
    <div className="tester">
      {kind === 'tools' && <ToolRunner form={form} />}
      {kind === 'mcp' && <McpRunner form={form} />}
      <div className="tester-bar">
        <strong>Try it before saving</strong>
        {kind !== 'agents' && (
          <label>
            Agent
            <select value={agent} onChange={(e) => setAgent(e.target.value)}>
              <option value="">a test agent</option>
              {state.catalog.agents.map((a) => (
                <option key={a.name}>{a.name}</option>
              ))}
            </select>
          </label>
        )}
        <label>
          Talk to
          <select value={via} onChange={(e) => setVia(e.target.value as 'direct' | 'team')}>
            <option value="direct">{kind === 'agents' ? 'this agent' : 'that agent'}</option>
            <option value="team">the {COORDINATOR}</option>
          </select>
        </label>
        {chat.turns.length > 0 && <button onClick={() => chat.reset()}>Clear</button>}
      </div>
      {problem && <p className="error" role="alert">{problem}</p>}
      <Thread
        turns={chat.turns}
        running={chat.running}
        onSend={send}
        onStop={chat.stop}
        onInspect={(t) => setInspected((was) => (was === t.id ? null : t.id))}
        placeholder="Test the draft…"
        empty={
          <div className="nap">
            <Raccoon />
            <p className="muted">Send a message to see how it behaves. The test uses the form as it is now and saves nothing.</p>
          </div>
        }
      />
      {turn && (
        <div className="inspector" style={tint(kind)}>
          <Activity turn={turn} agents={state.catalog.agents} debug={state.debug} onClose={() => setInspected(null)} />
        </div>
      )}
    </div>
  );
}

function ToolRunner({ form }: { form: Form }) {
  const [args, setArgs] = useState<string | null>(null);
  const [result, setResult] = useState('');
  const [busy, setBusy] = useState(false);
  const value = args ?? form.test_args;

  async function run() {
    setBusy(true);
    try {
      const out = await api<any>('/api/studio/tool-run', 'POST', { draft: toItem('tools', form), args: parseJson(value, 'Arguments') });
      const body = out.ok ? (typeof out.output === 'string' ? out.output : json(out.output)) : `Error: ${out.error}`;
      setResult(`${body}${out.logs ? `\n\n--- printed ---\n${out.logs}` : ''}\n\n${out.duration_ms} ms`);
    } catch (error) {
      setResult((error as Error).message);
    }
    setBusy(false);
  }

  return (
    <div className="card runner">
      <label>
        Run the code with these arguments
        <textarea className="code" rows={5} value={value} onChange={(e) => setArgs(e.target.value)} />
      </label>
      {form.allowed_hosts.trim() && <p className="muted">It may make requests to: {form.allowed_hosts}</p>}
      <button onClick={run} disabled={busy}>{busy ? 'Running…' : 'Run code'}</button>
      {result && <pre role="status">{result}</pre>}
    </div>
  );
}

function McpRunner({ form }: { form: Form }) {
  const [tools, setTools] = useState<{ name: string; description: string }[]>([]);
  const [tool, setTool] = useState('');
  const [args, setArgs] = useState('{}');
  const [result, setResult] = useState('');
  const [busy, setBusy] = useState(false);

  async function attempt(work: () => Promise<void>) {
    setBusy(true);
    setResult('');
    try {
      await work();
    } catch (error) {
      setResult((error as Error).message);
    }
    setBusy(false);
  }

  const connect = () =>
    attempt(async () => {
      setTools([]);
      const found = await api<typeof tools>('/api/studio/mcp/tools', 'POST', { draft: toItem('mcp', form) });
      setTools(found);
      setTool(found[0]?.name ?? '');
      setResult(`Connected: ${found.length} tool${found.length === 1 ? '' : 's'}.`);
    });
  const call = () =>
    attempt(async () => {
      const out = await api('/api/studio/mcp/call', 'POST', { draft: toItem('mcp', form), tool, args: parseJson(args, 'Arguments') });
      setResult(typeof out === 'string' ? out : json(out));
    });

  return (
    <div className="card runner">
      <button onClick={connect} disabled={busy}>{busy ? 'Working…' : 'Connect and list tools'}</button>
      {tools.length > 0 && (
        <>
          <label>
            Tool
            <select value={tool} onChange={(e) => setTool(e.target.value)}>
              {tools.map((t) => (
                <option key={t.name}>{t.name}</option>
              ))}
            </select>
          </label>
          <p className="muted">{tools.find((t) => t.name === tool)?.description}</p>
          <textarea className="code" rows={2} value={args} aria-label="Arguments (JSON)" onChange={(e) => setArgs(e.target.value)} />
          <button onClick={call} disabled={busy}>Call tool</button>
        </>
      )}
      {result && <pre role="status">{result}</pre>}
    </div>
  );
}
