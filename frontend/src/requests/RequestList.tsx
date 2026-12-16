/** What someone asked the Studio assistant for, newest first, with where each one stands. */
import { LABEL, type CreationRequest, type RequestStatus } from '../api';
import { Raccoon } from '../mascot/Raccoon';
import { Orb } from '../Orb';

export const STATUS: Record<RequestStatus, { label: string; tone: 'busy' | 'you' | 'done' | 'bad' | 'off' }> = {
  queued: { label: 'Queued', tone: 'busy' },
  working: { label: 'Working on it', tone: 'busy' },
  needs_input: { label: 'Has a question', tone: 'you' },
  ready: { label: 'Ready to try', tone: 'you' },
  saved: { label: 'Saved', tone: 'done' },
  failed: { label: 'Stuck', tone: 'bad' },
  cancelled: { label: 'Cancelled', tone: 'off' },
};

export const title = (r: CreationRequest) => {
  const text = r.saved ?? r.draft?.name ?? r.text.split(/\s+/).join(' ');
  return text.length > 48 ? `${text.slice(0, 47)}…` : text;
};

export const StatusChip = ({ status }: { status: RequestStatus }) => (
  <span className="chip status" data-tone={STATUS[status].tone}>{STATUS[status].label}</span>
);

interface Props {
  requests: CreationRequest[];
  current: string | null;
  onOpen: (id: string) => void;
}

export function RequestList({ requests, current, onOpen }: Props) {
  if (!requests.length)
    return (
      <div className="nap chats">
        <Raccoon />
        <p className="muted">Nothing asked for yet. What you ask the assistant for shows here, with where it stands.</p>
      </div>
    );
  return (
    <ul className="list">
      {requests.map((r) => (
        <li key={r.id} className={r.id === current ? 'on' : ''} data-off={r.status === 'cancelled'}>
          <button className="entry" onClick={() => onOpen(r.id)} title={r.text}>
            <Orb name={r.draft?.name ?? r.text} />
            <span className="text">
              {title(r)}
              <small>
                <StatusChip status={r.status} /> {r.plan ? LABEL[r.plan.kind].one : ''}
              </small>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
