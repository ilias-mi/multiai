export type Kind = 'agents' | 'skills' | 'tools' | 'mcp';

/** One agent, skill, tool or MCP server. Which fields it has depends on its kind. */
export interface Item {
  name: string;
  description: string;
  enabled: boolean;
  instructions?: string;
  load_on_demand?: boolean;
  model?: string | null;
  show_in_chat?: boolean;
  skills?: string[];
  tools?: string[];
  mcp_servers?: string[];
  code?: string;
  parameters?: unknown;
  allowed_hosts?: string[];
  test_args?: unknown;
  transport?: 'http' | 'stdio';
  url?: string;
  command?: string;
  args?: string[];
  env?: Record<string, string>;
  headers?: Record<string, string>;
}

export interface AppSettings {
  coordinator_instructions: string;
  model: string;
  effort: 'low' | 'medium' | 'high';
}

export interface AppState {
  backend: string;
  allow_stdio_mcp: boolean;
  debug: boolean;
  default_theme: string;
  settings: AppSettings;
  catalog: Record<Kind, Item[]>;
}

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
  folder: string;
  messages: StoredMessage[];
}

export interface StoredMessage {
  role: 'user' | 'assistant';
  agent?: string | null;
  content: string;
  trace?: any[];
}

export type RequestStatus = 'queued' | 'working' | 'needs_input' | 'ready' | 'saved' | 'failed' | 'cancelled';

export interface Question {
  question: string;
  options: string[];
  answer: string;
}

/** What the Studio assistant will make, what is settled, and what it still asks. */
export interface Plan {
  kind: 'agents' | 'skills';
  summary: string;
  agent: string | null;
  settled: string[];
  findings: { question: string; answer: string; source: string }[];
  questions: Question[];
}

/** Someone's wish for a new skill or agent, and the Studio assistant's work on it. */
export interface CreationRequest {
  id: string;
  text: string;
  status: RequestStatus;
  created_at: string;
  updated_at: string;
  plan: Plan | null;
  answered: Question[];
  draft: Item | null;
  reviews: { feedback: string; tried: string }[];
  saved: string | null;
  log: { at: string; step: string; message: string; detail: string }[];
}

export const LABEL: Record<Kind, { one: string; many: string }> = {
  agents: { one: 'agent', many: 'Agents' },
  skills: { one: 'skill', many: 'Skills' },
  tools: { one: 'tool', many: 'Tools' },
  mcp: { one: 'MCP server', many: 'MCP' },
};

export const COORDINATOR = 'coordinator';

const hue = (name: string) => [...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
export const tint = (name: string) => ({ '--hue': hue(name) }) as React.CSSProperties;

/** `crypto.randomUUID` only exists on https and localhost. */
export const uid = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join('');

async function request(path: string, method: string, body?: unknown, signal?: AbortSignal) {
  const res = await fetch(path, {
    method,
    signal,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${res.status})`);
  }
  return res;
}

export async function api<T = unknown>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await request(path, method, body);
  return (res.status === 204 ? null : await res.json()) as T;
}

/** Calls `onEvent` for each server-sent event of a POST response. */
export async function stream(path: string, body: unknown, onEvent: (event: any) => void, signal?: AbortSignal) {
  const res = await request(path, 'POST', body, signal);
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const chunks = (buffer + value).split('\n\n');
    buffer = chunks.pop()!;
    for (const chunk of chunks) if (chunk.startsWith('data:')) onEvent(JSON.parse(chunk.slice(5)));
  }
}
