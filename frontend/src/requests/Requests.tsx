/** Ask the Studio assistant for a skill or agent: answer its questions, try what it wrote, review it, then save it. */
import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { api, LABEL, type AppState, type CreationRequest, type Kind, type Plan, type Question } from '../api';
import { useAsk } from '../Dialogs';
import { Raccoon } from '../mascot/Raccoon';
import { toForm } from '../studio/form';
import { HELP } from '../studio/help';
import { Tester } from '../studio/Tester';
import { asText, useTurns } from '../turns';
import { StatusChip, title } from './RequestList';
import { waiting } from './useRequests';

interface Props {
  state: AppState;
  request: CreationRequest | null; // null: a new one.
  hidden: boolean;
  onChange: (request: CreationRequest) => void;
  onSaved: () => Promise<void>;
  onOpenInStudio: (kind: Kind, name: string) => void;
}

export function Requests({ request, hidden, ...props }: Props) {
  return (
    <div className="view requests" hidden={hidden}>
      {request ? <Detail key={request.id} request={request} {...props} /> : <NewRequest onCreated={props.onChange} />}
    </div>
  );
}

const EXAMPLES = [...HELP.skills.examples, ...HELP.agents.examples];

function NewRequest({ onCreated }: { onCreated: (request: CreationRequest) => void }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      onCreated(await api<CreationRequest>('/api/requests', 'POST', { text }));
      setText('');
      setError('');
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <div className="request-new">
      <h2>What should the team be able to do?</h2>
      <p className="muted">
        Describe it in your own words. The Studio assistant looks at your team and tries your agents (read-only) to find
        out what it can by itself. It only asks you what you need to decide. Then it writes a skill for one of your agents,
        or a new agent, for you to try and review until you are happy with it.
      </p>
      <form className="card" onSubmit={submit}>
        <label>
          Your request
          <textarea
            rows={6}
            required
            maxLength={5000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="For example: when someone asks for a recipe, the answerer should also list what to buy"
          />
        </label>
        {!text && (
          <div className="examples">
            {EXAMPLES.map((example) => (
              <button type="button" key={example} onClick={() => setText(example)}>{example}</button>
            ))}
          </div>
        )}
        <div className="row">
          <button className="primary" disabled={busy}>Ask the assistant</button>
          {error && <span className="error" role="alert">{error}</span>}
        </div>
      </form>
    </div>
  );
}

const PHASES = ['Plan', 'Write', 'Your review', 'Saved'];

function phase(r: CreationRequest) {
  if (r.status === 'saved') return PHASES.length;
  if (r.status === 'ready') return 2;
  return r.log.at(-1)?.step === 'write' ? 1 : 0;
}

const STEP: Record<string, string> = {
  request: 'Request', plan: 'Plan', look: 'Looked', run: 'Tried', question: 'Questions', answer: 'Answers',
  write: 'Write', review: 'Review', save: 'Saved', error: 'Problem',
};

const at = (iso: string) => new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', second: '2-digit' });

function Detail({ request: r, state, onChange, onSaved, onOpenInStudio }: Omit<Props, 'request' | 'hidden'> & { request: CreationRequest }) {
  const [tab, setTab] = useState<'edit' | 'test'>('edit'); // Only used where both halves do not fit.
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const ask = useAsk();
  const chat = useTurns(); // What the requester tried, which goes along with a review.
  const draft = JSON.stringify(r.draft);
  const form = useMemo(() => (r.draft ? toForm(r.draft) : null), [draft]);
  const kind = r.plan?.kind;
  const current = phase(r);
  const triable = form && kind && (r.status === 'ready' || r.status === 'saved');

  useEffect(() => chat.reset(), [draft]); // A new draft is tried afresh.

  async function act(action: string, body: object = {}) {
    setBusy(true);
    try {
      onChange(await api<CreationRequest>(`/api/requests/${r.id}/${action}`, 'POST', body));
      setError('');
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    const agent = kind === 'skills' && r.plan?.agent ? ` The agent “${r.plan.agent}” will follow it.` : '';
    const detail = `Everyone using the team gets it.${agent}`;
    if ((await ask({ title: `Save “${r.draft?.name}”?`, detail, action: 'Save' })) === null) return;
    if (await act('save')) await onSaved();
  }

  async function cancel() {
    if ((await ask({ title: 'Cancel this request?', detail: 'The assistant stops working on it. This cannot be undone.', action: 'Cancel request', danger: true })) === null) return;
    await act('cancel');
  }

  return (
    <div className="studio" data-tab={tab}>
      <div className="studio-tabs">
        <button className={tab === 'edit' ? 'on' : ''} onClick={() => setTab('edit')}>Assistant</button>
        <button className={tab === 'test' ? 'on' : ''} onClick={() => setTab('test')}>Try it</button>
      </div>
      <div className="editor">
        <h2>
          {title(r)}
          {kind && <span className="chip">{LABEL[kind].one}</span>}
          <StatusChip status={r.status} />
        </h2>
        <blockquote className="asked">{r.text}</blockquote>

        <ol className="stepper" aria-label="Where it stands">
          {PHASES.map((name, i) => (
            <li key={name} data-state={i < current ? 'done' : i > current ? 'todo' : r.status === 'failed' ? 'failed' : waiting(r) ? 'you' : r.status === 'cancelled' ? 'todo' : 'busy'}>
              {name}
            </li>
          ))}
        </ol>

        {(r.status === 'queued' || r.status === 'working') && (
          <div className="card working" role="status">
            <Raccoon mood="working" />
            <span>
              {r.log.at(-1)?.message}
              <small className="muted"> You can close this page: the work carries on, and the list shows when it needs you.</small>
            </span>
          </div>
        )}
        {r.status === 'needs_input' && r.plan && <Questions questions={r.plan.questions} busy={busy} onAnswer={(answers) => act('answers', { answers })} />}
        {r.status === 'ready' && (
          <Review
            tried={chat.turns.length}
            busy={busy}
            onSave={save}
            onReview={(feedback) => act('review', { feedback, tried: asText(chat.turns) })}
          />
        )}
        {r.status === 'failed' && (
          <div className="card">
            <strong>Something went wrong.</strong>
            <span className="muted">{r.log.at(-1)?.message}</span>
            <button className="primary" disabled={busy} onClick={() => act('retry')}>Try again</button>
          </div>
        )}
        {r.status === 'saved' && r.saved && kind && (
          <div className="card">
            <strong>Done: it is part of the team now.</strong>
            <span className="muted">{r.log.at(-1)?.message} Just ask in the chat.</span>
            <button onClick={() => onOpenInStudio(kind, r.saved!)}>Open in the Studio</button>
          </div>
        )}
        {error && <p className="error" role="alert">{error}</p>}

        {r.plan && <PlanCard plan={r.plan} />}
        {r.draft && kind && (
          <details>
            <summary>What I wrote</summary>
            <p><strong>{r.draft.name}</strong>: {r.draft.description}</p>
            {r.draft.instructions && <pre>{r.draft.instructions}</pre>}
            {!!r.draft.skills?.length && <p className="muted">Skills: {r.draft.skills.join(', ')}</p>}
            {!!r.draft.tools?.length && <p className="muted">Tools: {r.draft.tools.join(', ')}</p>}
          </details>
        )}
        {r.answered.length > 0 && (
          <details>
            <summary>Your answers</summary>
            <dl>
              {r.answered.map((q, i) => (
                <div key={i}><dt>{q.question}</dt><dd>{q.answer}</dd></div>
              ))}
            </dl>
          </details>
        )}

        <section>
          <h3>What happened</h3>
          <ol className="timeline">
            {r.log.map((entry, i) => (
              <li key={i} data-step={entry.step}>
                <span className="chip">{STEP[entry.step] ?? entry.step}</span>
                <time dateTime={entry.at}>{at(entry.at)}</time>
                {entry.detail ? (
                  <details>
                    <summary>{entry.message}</summary>
                    <pre>{entry.detail}</pre>
                  </details>
                ) : (
                  <p>{entry.message}</p>
                )}
              </li>
            ))}
          </ol>
        </section>
        {r.status !== 'saved' && r.status !== 'cancelled' && (
          <button className="danger cancel" disabled={busy} onClick={cancel}>Cancel request</button>
        )}
      </div>
      {triable ? (
        <Tester key={draft} kind={kind} form={form} state={state} agent={r.plan?.agent ?? ''} via="team" chat={chat} />
      ) : (
        <div className="tester">
          <div className="nap">
            <Raccoon mood={r.status === 'queued' || r.status === 'working' ? 'working' : 'idle'} />
            <p className="muted">
              {r.status === 'needs_input' ? 'Answer the questions first. You can try it here once it is written.' : 'You can try it here once it is written.'}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

function PlanCard({ plan }: { plan: Plan }) {
  return (
    <div className="card plan">
      <strong>The plan</strong>
      <p>{plan.summary}</p>
      <p className="muted">
        {plan.kind === 'agents' ? 'A new agent for the team.' : plan.agent ? `A skill for the agent “${plan.agent}”.` : 'A skill. No agent of the team fits yet, so it is tried with a test agent.'}
      </p>
      {plan.settled.length > 0 && (
        <>
          <h3>Settled</h3>
          <ul>{plan.settled.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </>
      )}
      {plan.findings.length > 0 && (
        <>
          <h3>Found out without asking you</h3>
          <ul className="findings">
            {plan.findings.map((f, i) => (
              <li key={i}>
                {f.question} <strong>{f.answer}</strong>
                <small className="muted">{f.source}</small>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

const YOU_DECIDE = 'You decide what is best.';

function Questions({ questions, busy, onAnswer }: { questions: Question[]; busy: boolean; onAnswer: (answers: string[]) => void }) {
  const [answers, setAnswers] = useState(() => questions.map(() => ''));
  const set = (i: number, value: string) => setAnswers((all) => all.map((a, j) => (j === i ? value : a)));
  return (
    <form
      className="card questions"
      onSubmit={(e) => {
        e.preventDefault();
        onAnswer(answers);
      }}
    >
      <strong>{questions.length === 1 ? 'One question' : 'A few questions'} only you can answer</strong>
      {questions.map((q, i) => (
        <fieldset key={i}>
          <legend>{q.question}</legend>
          <div className="examples" role="group" aria-label="Suggested answers">
            {[...q.options, YOU_DECIDE].map((option, j) => (
              <button type="button" key={option} aria-pressed={answers[i] === option} onClick={() => set(i, option)}>
                {option}
                {j === 0 && q.options.length > 0 && <small className="muted"> · suggested</small>}
              </button>
            ))}
          </div>
          <textarea rows={2} required maxLength={5000} value={answers[i]} aria-label="Your answer" placeholder="Pick one above or write your own" onChange={(e) => set(i, e.target.value)} />
        </fieldset>
      ))}
      <button className="primary" disabled={busy}>Continue</button>
    </form>
  );
}

function Review({ tried, busy, onSave, onReview }: { tried: number; busy: boolean; onSave: () => void; onReview: (feedback: string) => Promise<boolean> }) {
  const [text, setText] = useState('');
  return (
    <div className="card">
      <strong>Your turn: try it, then tell me what you think.</strong>
      <span className="muted">Send a few messages under “Try it”, as you would in the chat. It is tried with the real team and nothing is saved yet.</span>
      <div className="row">
        <button className="primary" disabled={busy} onClick={onSave}>I'm happy: save it</button>
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (await onReview(text)) setText('');
        }}
      >
        <label>
          Not quite? Say what should be different
          <textarea rows={3} required maxLength={5000} value={text} onChange={(e) => setText(e.target.value)} placeholder="For example: shorter answers, and always end with a question" />
        </label>
        <div className="row">
          <button disabled={busy || !text.trim()}>Improve it</button>
          {tried > 0 && <small className="muted">Your {tried} test message{tried > 1 ? 's go' : ' goes'} along, so I see what you saw.</small>}
        </div>
      </form>
    </div>
  );
}
