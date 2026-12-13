/** The app's own "are you sure?" and "what name?" boxes, in place of the browser's. */
import { createContext, useContext, useRef, useState, type ReactNode } from 'react';
import { Raccoon } from './mascot/Raccoon';

interface Question {
  title: string;
  detail?: string;
  action: string; // What the accepting button says.
  danger?: boolean; // Something gets lost: Cancel has the focus, so that Enter is safe.
  field?: { label: string; maxLength: number }; // Asks for a text.
}

interface Pending extends Question {
  id: number;
  done: (answer: string | null) => void;
}

/** Resolves to null when cancelled, else to the text typed (empty without a field). */
type Ask = (question: Question) => Promise<string | null>;

const Context = createContext<Ask>(async () => null);

export const useAsk = () => useContext(Context);

export function Dialogs({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const count = useRef(0);
  const ask: Ask = (question) => new Promise((done) => setPending({ ...question, id: ++count.current, done }));

  return (
    <Context.Provider value={ask}>
      {children}
      {pending && (
        <Box
          key={pending.id}
          {...pending}
          done={(answer) => {
            setPending(null);
            pending.done(answer);
          }}
        />
      )}
    </Context.Provider>
  );
}

function Box({ title, detail, action, danger, field, done }: Pending) {
  const [text, setText] = useState('');
  const dialog = useRef<HTMLDialogElement>(null);
  const answer = useRef<string | null>(null); // Stays null for Cancel and Escape.

  function open(element: HTMLDialogElement | null) {
    dialog.current = element;
    if (!element || element.open) return;
    element.showModal();
    element.querySelector<HTMLElement>('[data-focus]')?.focus();
  }

  return (
    <dialog className="ask" ref={open} onClose={() => done(answer.current)} aria-labelledby="ask-title">
      <form
        className="card"
        onSubmit={(e) => {
          e.preventDefault();
          answer.current = text.trim();
          dialog.current?.close();
        }}
      >
        <header>
          <Raccoon portrait mood={danger ? 'oops' : 'idle'} />
          <div>
            <h2 id="ask-title">{title}</h2>
            {detail && <p className="muted">{detail}</p>}
          </div>
        </header>
        {field && (
          <label>
            {field.label}
            <input data-focus maxLength={field.maxLength} value={text} onChange={(e) => setText(e.target.value)} />
          </label>
        )}
        <footer>
          <button type="button" data-focus={field ? undefined : true} onClick={() => dialog.current?.close()}>
            Cancel
          </button>
          <button className={danger ? 'danger solid' : 'primary'} disabled={field && !text.trim()}>
            {action}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
