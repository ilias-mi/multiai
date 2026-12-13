/** The messages of a conversation and the box to write the next one. Used by the chat and the Studio. */
import { useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import Markdown from 'react-markdown';
import gfm from 'remark-gfm';
import { tint } from './api';
import { CopyButton } from './CopyButton';
import { Icon } from './icons';
import { moodOf } from './mascot/mood';
import { Raccoon } from './mascot/Raccoon';
import { Orb } from './Orb';
import type { Turn } from './turns';

interface Props {
  turns: Turn[];
  running: boolean;
  empty: ReactNode;
  placeholder: string;
  onSend: (text: string) => void;
  onStop: () => void;
  onInspect?: (turn: Turn) => void;
}

export function Thread({ turns, running, empty, placeholder, onSend, onStop, onInspect }: Props) {
  const [text, setText] = useState('');
  const scroller = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);
  const [away, setAway] = useState(false); // Scrolled up, away from the newest message.
  const first = useRef<string>(undefined);

  useLayoutEffect(() => {
    const el = scroller.current;
    if (first.current !== turns[0]?.id) {
      // Another conversation: start at its newest message.
      first.current = turns[0]?.id;
      pinned.current = true;
      setAway(false);
    }
    // An empty thread starts at the top, so the welcome is not scrolled past.
    if (el && pinned.current) el.scrollTop = turns.length ? el.scrollHeight : 0;
  }, [turns]);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!text.trim() || running) return;
    pinned.current = true;
    setAway(false);
    onSend(text.trim());
    setText('');
  }

  return (
    <div className="thread">
      <div
        className="messages"
        ref={scroller}
        onScroll={(e) => {
          const el = e.currentTarget;
          pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
          setAway(!pinned.current && turns.length > 0);
        }}
      >
        <div className="column">
          {turns.length === 0 && empty}
          {turns.map((turn) => (
            <section key={turn.id} className="turn">
              <p className="question">{turn.question}</p>
              {onInspect && turn.runs.length > 0 && (
                <button className="team-line" onClick={() => onInspect(turn)}>
                  {turn.runs.map((r) => (
                    <span key={r.invocation} data-status={r.status} style={tint(r.agent)}>
                      {r.agent}
                    </span>
                  ))}
                </button>
              )}
              {turn.replies.map((reply) => (
                <article key={reply.id} className="reply" style={tint(reply.agent)}>
                  <header>
                    <Orb name={reply.agent} />
                    {reply.agent}
                    {!turn.running && <CopyButton text={reply.content} />}
                  </header>
                  <div className="markdown">
                    <Markdown remarkPlugins={[gfm]} components={{ a: (p) => <a {...p} target="_blank" rel="noreferrer" /> }}>
                      {reply.content}
                    </Markdown>
                  </div>
                </article>
              ))}
              {turn.notices.map((n, i) => (
                <p key={i} className="notice">{n}</p>
              ))}
              {turn.error && (
                <div className="oops">
                  <Raccoon mood="oops" />
                  <p className="error" role="alert">{turn.error}</p>
                </div>
              )}
              {turn.running && (
                <p className="working" role="status">
                  <Raccoon mood={moodOf(turn)} />
                  <span>{moodOf(turn) === 'working' ? 'Rummaging with the team…' : 'Thinking…'}</span>
                </p>
              )}
            </section>
          ))}
        </div>
      </div>
      {away && (
        <div className="latest-anchor">
          <button
            className="latest"
            onClick={() => {
              pinned.current = true;
              setAway(false);
              scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
            }}
          >
            <Icon name="down" /> Latest
          </button>
        </div>
      )}
      <form className="composer column" onSubmit={submit}>
        <textarea
          rows={1}
          value={text}
          placeholder={placeholder}
          aria-label="Message"
          maxLength={20000}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
        />
        {running ? (
          <button type="button" className="primary" onClick={onStop} aria-label="Stop">
            <Icon name="stop" />
          </button>
        ) : (
          <button className="primary" disabled={!text.trim()} aria-label="Send">
            <Icon name="send" />
          </button>
        )}
      </form>
    </div>
  );
}
