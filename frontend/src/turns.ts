/** A conversation as turns: a question, what each agent did, and what was said back. */
import { useRef, useState } from 'react';
import { stream, uid, type StoredMessage } from './api';

export type Status = 'running' | 'done' | 'failed' | 'stopped';

export interface Call {
  id: string;
  tool: string;
  args: string;
  result: string | null;
  ok: boolean | null;
}

export interface Usage {
  llm_calls: number;
  input_tokens: number;
  output_tokens: number;
  cached_tokens?: number; // Part of input_tokens. Absent in chats stored before it was counted.
}

export interface Run {
  invocation: string;
  agent: string;
  task: string;
  skills: string[];
  visible: boolean;
  output: string;
  calls: Call[];
  status: Status;
  error?: string;
  usage?: Usage;
  started?: number;
  ended?: number;
}

export interface Reply {
  id: string;
  agent: string;
  content: string;
}

export interface Turn {
  id: string;
  question: string;
  replies: Reply[];
  runs: Run[];
  notices: string[];
  error?: string;
  running: boolean;
}

const newTurn = (question: string, running: boolean): Turn => ({ id: uid(), question, replies: [], runs: [], notices: [], running });

export function fromStored(messages: StoredMessage[]): Turn[] {
  const turns: Turn[] = [];
  for (const m of messages) {
    if (m.role === 'user') turns.push({ ...newTurn(m.content, false), runs: (m.trace ?? []) as Run[] });
    else turns.at(-1)?.replies.push({ id: uid(), agent: m.agent ?? 'coordinator', content: m.content });
  }
  return turns;
}

export const asHistory = (turns: Turn[]): StoredMessage[] =>
  turns.flatMap((t) => [
    { role: 'user' as const, content: t.question },
    ...t.replies.map((r) => ({ role: 'assistant' as const, agent: r.agent, content: r.content })),
  ]);

/** The turn after one AG-UI event. */
function apply(turn: Turn, event: any): Turn {
  const v = event.value;
  const run = (change: (r: Run) => Partial<Run>): Turn => ({
    ...turn,
    runs: turn.runs.map((r) => (r.invocation === v.invocation ? { ...r, ...change(r) } : r)),
  });
  switch (event.type) {
    case 'TEXT_MESSAGE_START':
      return { ...turn, replies: [...turn.replies, { id: event.messageId, agent: event.name, content: '' }] };
    case 'TEXT_MESSAGE_CONTENT':
      return { ...turn, replies: turn.replies.map((r) => (r.id === event.messageId ? { ...r, content: r.content + event.delta } : r)) };
    case 'RUN_ERROR':
      return { ...turn, error: event.message };
    case 'RUN_FINISHED':
      return { ...turn, running: false };
    case 'CUSTOM':
      break;
    default:
      return turn;
  }
  switch (event.name) {
    case 'agent_start':
      return {
        ...turn,
        runs: [...turn.runs, { ...v, output: '', calls: [], status: 'running', started: Date.now() }],
      };
    case 'internal_text':
      return run((r) => ({ output: r.output + v.text }));
    case 'tool_call':
      return run((r) => ({ calls: [...r.calls, { id: v.call_id, tool: v.tool, args: v.args, result: null, ok: null }] }));
    case 'tool_result':
      return run((r) => ({ calls: r.calls.map((c) => (c.id === v.call_id ? { ...c, result: v.result, ok: v.ok } : c)) }));
    case 'agent_end':
      return run(() => ({ status: 'done', ended: Date.now() }));
    case 'agent_error':
      return run(() => ({ status: 'failed', error: v.message, ended: Date.now() }));
    case 'usage':
      return run(() => ({ usage: { llm_calls: v.llm_calls, input_tokens: v.input_tokens, output_tokens: v.output_tokens, cached_tokens: v.cached_tokens } }));
    case 'notice':
      return { ...turn, notices: [...turn.notices, v.message] };
    default:
      return turn;
  }
}

/** However the stream ended, nobody is still working. */
const close = (turn: Turn): Turn => ({
  ...turn,
  running: false,
  runs: turn.runs.map((r) => (r.status === 'running' ? { ...r, status: 'stopped', ended: Date.now() } : r)),
});

export type Chat = ReturnType<typeof useTurns>;

/** The turns as plain text, e.g. to tell someone what was tried. */
export const asText = (turns: Turn[]) =>
  turns.map((t) => [`User: ${t.question}`, ...t.replies.map((r) => `${r.agent}: ${r.content}`)].join('\n')).join('\n\n');

export function useTurns() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [running, setRunning] = useState(false);
  const abort = useRef<AbortController | null>(null);

  async function send(question: string, path: string, body: unknown) {
    const controller = new AbortController();
    abort.current = controller;
    let turn = newTurn(question, true);
    setTurns((all) => [...all, turn]);
    // Only updates: after `reset`, a late event must not bring the turn back.
    const publish = () => setTurns((all) => all.map((t) => (t.id === turn.id ? turn : t)));
    setRunning(true);
    try {
      await stream(path, body, (event) => {
        turn = apply(turn, event);
        publish();
      }, controller.signal);
      if (turn.running && !turn.error) turn = { ...turn, error: 'The connection closed before the answer was complete.' };
    } catch (error) {
      if (!controller.signal.aborted) turn = { ...turn, error: (error as Error).message };
    }
    turn = close(turn);
    publish();
    if (abort.current === controller) setRunning(false);
  }

  const stop = () => abort.current?.abort();
  const reset = (next: Turn[] = []) => {
    stop();
    abort.current = null;
    setRunning(false);
    setTurns(next);
  };
  return { turns, running, send, stop, reset };
}
