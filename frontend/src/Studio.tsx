/** Draft, edit and try one library entry. Nothing is written until Save. */
import { useEffect, useState, type FormEvent } from 'react';
import { api, LABEL, stream, type AppState, type Kind } from './api';
import { useAsk } from './Dialogs';
import { Raccoon } from './mascot/Raccoon';
import { json, toForm, toItem, type Form } from './studio/form';
import { HELP, slug } from './studio/help';
import { Tester } from './studio/Tester';

export interface Target {
  kind: Kind;
  name: string | null; // null: a new entry.
  key: number;
}

interface Props {
  target: Target;
  state: AppState;
  hidden: boolean;
  onChange: (name: string | null) => Promise<void>;
  onDirty: (dirty: boolean) => void;
}

export function Studio({ target, state, hidden, onChange, onDirty }: Props) {
  const { kind } = target;
  const stored = state.catalog[kind].find((i) => i.name === target.name);
  const [form, setForm] = useState(() => toForm(stored));
  const [wish, setWish] = useState('');
  const [status, setStatus] = useState<{ text: string; bad?: boolean }>({ text: '' });
  const ask = useAsk();
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<'edit' | 'test'>('edit'); // Only used where both do not fit.
  const [saved, setSaved] = useState(() => json(form));
  const dirty = json(form) !== saved;
  const [beforeDraft, setBeforeDraft] = useState<Form | null>(null); // What "Undo draft" brings back.

  // Closing or reloading the page would lose the changes.
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener('beforeunload', warn);
    return () => removeEventListener('beforeunload', warn);
  }, [dirty]);

  // The sidebar toggle saves on its own: follow it, or the next Save would undo it.
  useEffect(() => {
    if (!stored) return;
    setForm((f) => ({ ...f, enabled: stored.enabled }));
    setSaved((s) => json({ ...JSON.parse(s), enabled: stored.enabled }));
  }, [stored?.enabled]);

  const update = (fields: Partial<Form>) => {
    setForm((f) => ({ ...f, ...fields }));
    onDirty(true);
  };
  const fail = (error: unknown) => setStatus({ text: (error as Error).message, bad: true });

  async function generate(event: FormEvent) {
    event.preventDefault();
    const before = form;
    setBusy(true);
    setBeforeDraft(null);
    setStatus({ text: 'Drafting…' });
    try {
      const current = stored || dirty ? toItem(kind, before) : null;
      let done = false;
      await stream('/api/studio/draft', { kind, wish, current }, (e) => {
        if (e.type === 'partial') {
          const text = ['name', 'description', 'instructions', 'code'].filter((k) => typeof e.fields[k] === 'string');
          update(Object.fromEntries(text.map((k) => [k, e.fields[k]])));
        }
        if (e.type === 'draft') {
          done = true;
          // Choices the builder does not make stay as they were.
          update(toForm({ ...e.item, enabled: before.enabled, model: before.model || null }));
          setBeforeDraft(before);
          setWish('');
          setStatus({ text: 'Draft ready. Check it, try it, then save.' });
        }
        if (e.type === 'error') throw new Error(e.message);
      });
      if (!done) throw new Error('The draft was cut off.');
    } catch (error) {
      setForm(before); // Never leave half a draft behind.
      fail(error);
    }
    setBusy(false);
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      const item = toItem(kind, form);
      const other = item.name !== target.name && state.catalog[kind].some((i) => i.name === item.name);
      const title = `Replace the existing ${LABEL[kind].one} “${item.name}”?`;
      if (other && (await ask({ title, action: 'Replace', danger: true })) === null) return;
      // Hidden secrets can only be restored under the name they were stored with.
      if (item.name !== target.name && Object.values({ ...item.env, ...item.headers }).includes('••••'))
        throw new Error('Type the hidden values again to save under a new name.');
      await api(`/api/catalog/${kind}`, 'PUT', item);
      setSaved(json(form));
      setBeforeDraft(null);
      onDirty(false);
      setStatus({ text: 'Saved.' });
      await onChange(item.name);
    } catch (error) {
      fail(error);
    }
  }

  async function remove() {
    if (!target.name) return;
    const title = `Delete ${LABEL[kind].one} “${target.name}”?`;
    if ((await ask({ title, action: 'Delete', danger: true })) === null) return;
    try {
      await api(`/api/catalog/${kind}/${target.name}`, 'DELETE');
      onDirty(false);
      await onChange(null);
    } catch (error) {
      fail(error);
    }
  }

  const field = (key: keyof Form, label: string, { rows = 0, hint = '', ...props }: Record<string, unknown> & { rows?: number; hint?: string } = {}) => {
    const change = (value: string) => update({ [key]: key === 'name' ? slug(value) : value });
    return (
      <div className="field">
        <label>
          {label}
          {rows ? (
            <textarea rows={rows} value={form[key] as string} onChange={(e) => change(e.target.value)} {...props} />
          ) : (
            <input value={form[key] as string} onChange={(e) => change(e.target.value)} {...props} />
          )}
        </label>
        {hint && <small>{hint}</small>}
      </div>
    );
  };
  const check = (key: 'enabled' | 'load_on_demand' | 'show_in_chat', label: string, hint: string) => (
    <label className="check described">
      <input type="checkbox" checked={form[key]} onChange={(e) => update({ [key]: e.target.checked })} />
      <span>
        {label}
        <small>{hint}</small>
      </span>
    </label>
  );
  const pick = (key: 'skills' | 'tools' | 'mcp_servers', of: Kind, label: string) => (
    <fieldset>
      <legend>{label}</legend>
      {state.catalog[of].length === 0 && <span className="muted">None yet. Create one under the {LABEL[of].many} tab.</span>}
      {state.catalog[of].map((i) => (
        <label key={i.name} className="check described">
          <input
            type="checkbox"
            checked={form[key].includes(i.name)}
            onChange={(e) => update({ [key]: e.target.checked ? [...form[key], i.name] : form[key].filter((n) => n !== i.name) })}
          />
          <span>
            {i.name}
            {!i.enabled && ' (off)'}
            <small>{i.description}</small>
          </span>
        </label>
      ))}
    </fieldset>
  );

  return (
    <div
      className="studio"
      data-tab={tab}
      hidden={hidden}
      onKeyDown={(e) => {
        if (e.key.toLowerCase() !== 's' || !(e.ctrlKey || e.metaKey)) return;
        e.preventDefault(); // Not the browser's "save page".
        if (!busy) e.currentTarget.querySelector<HTMLFormElement>('form.entry-form')?.requestSubmit();
      }}
    >
      <div className="studio-tabs">
        <button className={tab === 'edit' ? 'on' : ''} onClick={() => setTab('edit')}>Edit</button>
        <button className={tab === 'test' ? 'on' : ''} onClick={() => setTab('test')}>Test</button>
      </div>
      <div className="editor">
        <h2>
          {target.name ?? `New ${LABEL[kind].one}`}
          {target.name && <span className="chip">{LABEL[kind].one}</span>}
          {dirty && <span className="chip warn">unsaved</span>}
        </h2>
        <p className="muted about">{HELP[kind].about}</p>
        {kind !== 'mcp' && (
          <form className="card" onSubmit={generate}>
            <label>
              {stored ? 'Change it with AI' : 'Start with AI, or fill in the form below yourself'}
              <textarea
                rows={2}
                required
                maxLength={5000}
                value={wish}
                placeholder={stored ? 'What should be different?' : `Describe the ${LABEL[kind].one} you want`}
                onChange={(e) => setWish(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault();
                    if (!busy) e.currentTarget.form?.requestSubmit();
                  }
                }}
              />
            </label>
            {!stored && !wish && (
              <div className="examples">
                {HELP[kind].examples.map((text) => (
                  <button type="button" key={text} onClick={() => setWish(text)}>{text}</button>
                ))}
              </div>
            )}
            <div className="row">
              <button className="primary" disabled={busy}>
                {busy && <Raccoon portrait className="inline" mood="working" />}
                {busy ? 'Drafting…' : 'Draft with AI'}
              </button>
              {beforeDraft && (
                <button
                  type="button"
                  onClick={() => {
                    update(beforeDraft);
                    setBeforeDraft(null);
                    setStatus({ text: 'Draft undone.' });
                  }}
                >
                  Undo draft
                </button>
              )}
            </div>
          </form>
        )}
        <form className="card entry-form" onSubmit={save}>
          {field('name', 'Name', { required: true, pattern: '[a-z][a-z0-9\\-]{1,39}', placeholder: 'for-example-travel-planner', hint: 'Starts with a letter. Spaces become dashes.' })}
          {field('description', 'Description', {
            required: true,
            maxLength: 300,
            placeholder: 'Plans day trips and suggests sights',
            hint: kind === 'agents' ? 'The coordinator reads this to decide when to use the agent.' : 'One line saying when to use it.',
          })}
          {(kind === 'agents' || kind === 'skills') &&
            field('instructions', 'Instructions', { rows: 10, required: true, placeholder: kind === 'agents' ? 'You are a … Always … Never …' : 'When asked to …, do this: …' })}
          {kind === 'skills' && check('load_on_demand', 'Load only when needed', 'For long, rarely used skills: the agent reads it when it asks.')}
          {kind === 'agents' && (
            <>
              {pick('skills', 'skills', 'Skills it follows')}
              {pick('tools', 'tools', 'Tools it can call')}
              {pick('mcp_servers', 'mcp', 'MCP servers it can use')}
              <details>
                <summary>Advanced</summary>
                {field('model', 'Model', { placeholder: `default (${state.settings.model})`, hint: 'Leave empty to use the default.' })}
                {check('show_in_chat', 'Answer in the chat directly', 'Off: only the coordinator sees its result and writes the answer.')}
              </details>
            </>
          )}
          {kind === 'tools' && (
            <>
              {field('code', 'Python code', { rows: 14, className: 'code', spellCheck: false, required: true, hint: 'Define async def main(...). It runs in a sandbox without files or packages.' })}
              {field('allowed_hosts', 'Websites it may call', { placeholder: 'api.example.com', hint: 'Host names, separated by commas. Empty: no internet access.' })}
              <details>
                <summary>Arguments it takes</summary>
                {field('parameters', 'Parameters (JSON schema)', { rows: 7, className: 'code', spellCheck: false })}
                {field('test_args', 'Example arguments (JSON)', { rows: 3, className: 'code', spellCheck: false, hint: 'Filled in when you run the code on the right.' })}
              </details>
            </>
          )}
          {kind === 'mcp' && (
            <>
              <label>
                Transport
                <select value={form.transport} onChange={(e) => update({ transport: e.target.value as Form['transport'] })}>
                  <option value="http">Streamable HTTP</option>
                  <option value="stdio" disabled={!state.allow_stdio_mcp}>stdio (runs a command on this machine)</option>
                </select>
              </label>
              {form.transport === 'http' ? (
                <>
                  {field('url', 'URL', { placeholder: 'https://example.com/mcp' })}
                  {field('headers', 'Headers, one NAME=value per line', { rows: 3, hint: 'Write secrets as ${VAR} to keep them out of the file.', className: 'code', placeholder: 'Authorization=Bearer ${MY_TOKEN}' })}
                </>
              ) : (
                <>
                  <p className="notice">This command runs on your machine with your permissions, also when you only test it.</p>
                  {field('command', 'Command', { placeholder: 'npx' })}
                  {field('args', 'Arguments, one per line', { rows: 3, className: 'code' })}
                  {field('env', 'Environment, one NAME=value per line', { rows: 3, className: 'code', placeholder: 'API_KEY=${API_KEY}' })}
                </>
              )}
            </>
          )}
          {check('enabled', 'Enabled', 'Switched off, the team does not use it.')}
          <div className="actions">
            <button className="primary" disabled={busy} title="Ctrl or ⌘ + S">
              {target.name && form.name !== target.name ? 'Save as new' : 'Save'}
            </button>
            {target.name && (
              <button type="button" className="danger" disabled={busy} onClick={remove}>Delete</button>
            )}
            <span key={status.text} className={status.bad ? 'error' : 'muted'} role="status">{status.text}</span>
          </div>
        </form>
      </div>
      <Tester kind={kind} form={form} state={state} />
    </div>
  );
}

