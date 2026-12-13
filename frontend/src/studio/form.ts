/** Between a library entry and the text being typed in its form. */
import type { Item, Kind } from '../api';

/** The editable form of an entry: structured fields are kept as the text being typed. */
export type Form = Required<Pick<Item, 'name' | 'description' | 'enabled'>> & {
  instructions: string;
  load_on_demand: boolean;
  model: string;
  show_in_chat: boolean;
  skills: string[];
  tools: string[];
  mcp_servers: string[];
  code: string;
  parameters: string;
  allowed_hosts: string;
  test_args: string;
  transport: 'http' | 'stdio';
  url: string;
  command: string;
  args: string;
  env: string;
  headers: string;
};

export const json = (value: unknown) => JSON.stringify(value, null, 2);
const lines = (map?: Record<string, string>) => Object.entries(map ?? {}).map(([k, v]) => `${k}=${v}`).join('\n');
const pairs = (text: string) =>
  Object.fromEntries(
    text
      .split('\n')
      .filter((l) => l.trim())
      .map((l) => {
        const at = l.indexOf('=');
        if (at < 1) throw new Error(`Write one NAME=value per line, not “${l}”`);
        return [l.slice(0, at).trim(), l.slice(at + 1)];
      }),
  );

export function parseJson(text: string, label: string) {
  try {
    return JSON.parse(text || '{}');
  } catch {
    throw new Error(`${label} is not valid JSON`);
  }
}

export const toForm = (item?: Partial<Item>): Form => ({
  name: item?.name ?? '',
  description: item?.description ?? '',
  enabled: item?.enabled ?? true,
  instructions: item?.instructions ?? '',
  load_on_demand: item?.load_on_demand ?? false,
  model: item?.model ?? '',
  show_in_chat: item?.show_in_chat ?? false,
  skills: item?.skills ?? [],
  tools: item?.tools ?? [],
  mcp_servers: item?.mcp_servers ?? [],
  code: item?.code ?? 'async def main():\n    return "hello"\n',
  parameters: json(item?.parameters ?? { type: 'object', properties: {} }),
  allowed_hosts: (item?.allowed_hosts ?? []).join(', '),
  test_args: json(item?.test_args ?? {}),
  transport: item?.transport ?? 'http',
  url: item?.url ?? '',
  command: item?.command ?? '',
  args: (item?.args ?? []).join('\n'),
  env: lines(item?.env),
  headers: lines(item?.headers),
});

export function toItem(kind: Kind, f: Form): Item {
  const base = { name: f.name, description: f.description, enabled: f.enabled };
  if (kind === 'skills') return { ...base, instructions: f.instructions, load_on_demand: f.load_on_demand };
  if (kind === 'agents')
    return {
      ...base,
      instructions: f.instructions,
      model: f.model.trim() || null,
      show_in_chat: f.show_in_chat,
      skills: f.skills,
      tools: f.tools,
      mcp_servers: f.mcp_servers,
    };
  if (kind === 'tools')
    return {
      ...base,
      code: f.code,
      parameters: parseJson(f.parameters, 'Parameters'),
      allowed_hosts: f.allowed_hosts.split(',').map((h) => h.trim()).filter(Boolean),
      test_args: parseJson(f.test_args, 'Test arguments'),
    };
  return {
    ...base,
    transport: f.transport,
    url: f.url,
    command: f.command,
    args: f.args.split('\n').filter((a) => a !== ''),
    env: pairs(f.env),
    headers: pairs(f.headers),
  };
}
