import { useCallback, useEffect, useState } from 'react';
import { api, LABEL, uid, type AppState, type Conversation, type Item, type Kind } from './api';
import { Activity } from './Activity';
import { ConversationList } from './ConversationList';
import { useAsk } from './Dialogs';
import { greeting } from './greetings';
import { Icon } from './icons';
import { moodOf } from './mascot/mood';
import { Raccoon } from './mascot/Raccoon';
import { RequestList } from './requests/RequestList';
import { Requests } from './requests/Requests';
import { useRequests, waiting } from './requests/useRequests';
import { Settings } from './Settings';
import { Studio, type Target } from './Studio';
import { Orb } from './Orb';
import { Thread } from './Thread';
import { useConversations } from './useConversations';
import { useTheme } from './themes/ThemeProvider';
import { fromStored, useTurns } from './turns';

const KINDS = Object.keys(LABEL) as Kind[];
const SUGGESTIONS = ['What can the team do?', 'Tell me a joke and explain how kites fly', 'Write a short story about a lighthouse'];
const LAST = 'multiai.conversation';

type Drawer = 'library' | 'activity' | null;

export function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [threadId, setThreadId] = useState(() => localStorage.getItem(LAST) ?? uid());
  const [view, setView] = useState<'chat' | 'requests' | 'studio'>('chat');
  const [drawer, setDrawer] = useState<Drawer>(null); // Only used where the side panels do not fit.
  const [kind, setKind] = useState<Kind>('agents');
  const [target, setTarget] = useState<Target>({ kind: 'agents', name: null, key: 0 });
  const [studioDirty, setStudioDirty] = useState(false);
  const [inspected, setInspected] = useState<string | null>(null); // null follows the latest turn.
  const [settings, setSettings] = useState(false);
  const [error, setError] = useState('');
  const [requestId, setRequestId] = useState<string | null>(null); // null: a new request.
  const { requests, update: updateRequest } = useRequests(setError);
  const forYou = requests.filter(waiting).length;
  const chat = useTurns();
  const ask = useAsk();
  const { setDefault } = useTheme();

  const attempt = useCallback(async (work: () => Promise<void>) => {
    try {
      await work();
      setError('');
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  const { conversations, refreshList, remove, removeAll, move } = useConversations(attempt, {
    current: threadId,
    onCurrentGone: () => newChat(),
  });
  const refresh = useCallback(() => attempt(async () => setState(await api<AppState>('/api/state'))), [attempt]);

  const open = (id: string) =>
    attempt(async () => {
      const found = await api<Conversation>(`/api/conversations/${id}`);
      chat.reset(fromStored(found.messages));
      setThreadId(id);
      setInspected(null);
      setView('chat');
      setDrawer(null);
    });

  useEffect(() => {
    void refresh();
    // A reload continues the last conversation, if it got as far as being stored.
    void refreshList().then((list) => {
      if (list?.some((c) => c.id === threadId)) void open(threadId);
    });
  }, []);
  useEffect(() => localStorage.setItem(LAST, threadId), [threadId]);
  useEffect(() => void (state && setDefault(state.default_theme)), [state?.default_theme]);
  useEffect(() => {
    const close = (e: KeyboardEvent) => e.key === 'Escape' && setDrawer(null);
    addEventListener('keydown', close);
    return () => removeEventListener('keydown', close);
  }, []);

  function newChat() {
    chat.reset();
    setThreadId(uid());
    setInspected(null);
    setView('chat');
    setDrawer(null);
  }

  async function send(message: string) {
    setInspected(null);
    await chat.send(message, '/api/agui', {
      threadId,
      runId: uid(),
      state: {},
      messages: [{ id: uid(), role: 'user', content: message }],
      tools: [],
      context: [],
      forwardedProps: {},
    });
    await refreshList();
    setTimeout(refreshList, 800); // A stopped turn is saved after the stream has closed.
  }

  /** Puts an entry in the editor. False if that would lose changes the user wants to keep. */
  async function load(of: Kind, name: string | null) {
    if (target.kind === of && target.name === name && name !== null) return true;
    if (studioDirty && (await ask({ title: 'Discard the unsaved draft?', action: 'Discard', danger: true })) === null) return false;
    setStudioDirty(false);
    setTarget((t) => ({ kind: of, name, key: t.key + 1 }));
    return true;
  }

  /** The list and the editor change together: a blank form of the chosen kind. */
  async function switchKind(of: Kind) {
    if (of !== kind && (await load(of, null))) setKind(of);
  }

  async function edit(of: Kind, name: string | null) {
    if (!(await load(of, name))) return;
    setView('studio');
    setDrawer(null);
  }

  const toggle = (of: Kind, item: Item) =>
    attempt(async () => {
      await api(`/api/catalog/${of}`, 'PUT', { ...item, enabled: !item.enabled });
      await refresh();
    });

  const turn = chat.turns.find((t) => t.id === inspected) ?? chat.turns.at(-1);
  const busy = [...new Set(turn?.runs.filter((r) => r.status === 'running').map((r) => r.agent))];

  return (
    <div className="shell" data-view={view} data-drawer={drawer ?? undefined}>
      <aside className="side sidebar" aria-label="Library and conversations">
        <div className="brand">
          <Raccoon portrait className="logo" mood={moodOf(chat.turns.at(-1))} />
          <h1>multiai</h1>
          <button className="icon-button close" onClick={() => setDrawer(null)} aria-label="Close menu">
            <Icon name="close" />
          </button>
        </div>
        <div className="segmented views">
          <button className={view === 'chat' ? 'on' : ''} onClick={() => { setView('chat'); setDrawer(null); }}>
            <Icon name="chat" /> Chat
          </button>
          <button className={view === 'requests' ? 'on' : ''} onClick={() => { setView('requests'); setDrawer(null); }}>
            <span className="with-badge">
              <Icon name="spark" />
              {forYou > 0 && <span className="badge" title={`${forYou} waiting for you`}>{forYou}</span>}
            </span>
            Assistant
          </button>
          <button className={view === 'studio' ? 'on' : ''} onClick={() => { setView('studio'); setDrawer(null); }}>
            <Icon name="wand" /> Studio
          </button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {view === 'chat' ? (
          <>
            <button className="primary" onClick={newChat}>
              <Icon name="plus" /> New chat
            </button>
            <ConversationList
              conversations={conversations}
              current={threadId}
              running={chat.running}
              onOpen={open}
              onMove={move}
              onDelete={remove}
              onDeleteAll={removeAll}
            />
          </>
        ) : view === 'requests' ? (
          <>
            <button className="primary" onClick={() => { setRequestId(null); setDrawer(null); }}>
              <Icon name="plus" /> New request
            </button>
            <RequestList requests={requests} current={requestId} onOpen={(id) => { setRequestId(id); setDrawer(null); }} />
          </>
        ) : (
          <>
            <div className="segmented kinds" role="tablist">
              {KINDS.map((k) => (
                <button key={k} role="tab" aria-selected={kind === k} className={kind === k ? 'on' : ''} onClick={() => switchKind(k)}>
                  {LABEL[k].many}
                </button>
              ))}
            </div>
            <button className="primary" onClick={() => edit(kind, null)}>
              <Icon name="plus" /> New {LABEL[kind].one}
            </button>
            <ul className="list">
              {state?.catalog[kind].length === 0 && <li className="muted">Nothing here yet.</li>}
              {state?.catalog[kind].map((item) => (
                <li key={item.name} className={target.kind === kind && target.name === item.name ? 'on' : ''} data-off={!item.enabled}>
                  <button className="entry" onClick={() => edit(kind, item.name)} title={item.description}>
                    <Orb name={item.name} />
                    <span className="text">
                      {item.name}
                      <small>{item.description}</small>
                    </span>
                  </button>
                  <input type="checkbox" checked={item.enabled} onChange={() => toggle(kind, item)} aria-label={`${item.name} enabled`} title="Enabled" />
                </li>
              ))}
            </ul>
          </>
        )}
        <button className="footer" onClick={() => setSettings(true)} disabled={!state}>
          <Icon name="gear" /> {state ? `${state.settings.model} · ${state.backend}` : 'Settings'}
        </button>
      </aside>

      <main>
        <header className="topbar">
          <button className="icon-button menu" onClick={() => setDrawer('library')} aria-label="Open menu">
            <Icon name="menu" />
          </button>
          {view === 'chat' ? (
            <>
              <button className="activity-toggle" onClick={() => setDrawer('activity')}>
                {busy.length ? busy.slice(0, 3).map((n) => <Orb key={n} name={n!} />) : <Icon name="activity" />}
                <span>Activity</span>
              </button>
            </>
          ) : (
            <strong>{view === 'studio' ? 'Studio' : 'Studio assistant'}</strong>
          )}
        </header>
        {/* Both stay mounted, so switching views loses neither the chat nor a draft. */}
        <div className="view" hidden={view !== 'chat'}>
          <Thread
            turns={chat.turns}
            running={chat.running}
            onSend={send}
            onStop={chat.stop}
            onInspect={(t) => { setInspected(t.id); setDrawer('activity'); }}
            placeholder="Ask the team anything…"
            empty={
              <div className="hero">
                <Raccoon className="hero-raccoon" label="The multiai raccoon" />
                <h2>{greeting(threadId)}</h2>
                <p className="muted">The coordinator picks the right agents, and they can work at the same time.</p>
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            }
          />
        </div>
        {state && (
          <Requests
            hidden={view !== 'requests'}
            state={state}
            request={requests.find((r) => r.id === requestId) ?? null}
            onChange={(r) => {
              updateRequest(r);
              setRequestId(r.id);
            }}
            onSaved={refresh}
            onOpenInStudio={async (of, name) => {
              if (!(await load(of, name))) return;
              setKind(of);
              setView('studio');
            }}
          />
        )}
        {state && (
          <Studio
            key={target.key}
            hidden={view !== 'studio'}
            target={target}
            state={state}
            onDirty={setStudioDirty}
            onChange={async (name) => {
              await refresh();
              // Saving keeps the form and its test chat; only the entry it belongs to changes.
              setTarget((t) => ({ ...t, name, key: name === null ? t.key + 1 : t.key }));
            }}
          />
        )}
      </main>

      {view === 'chat' && <Activity turn={turn} agents={state?.catalog.agents ?? []} debug={state?.debug ?? false} onClose={() => setDrawer(null)} />}
      <div className="scrim" onClick={() => setDrawer(null)} />
      {settings && state && <Settings value={state.settings} onClose={() => setSettings(false)} onSaved={refresh} />}
    </div>
  );
}
