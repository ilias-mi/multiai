/** The stored chats: loose ones and folders, moving between them, and deleting. */
import { useState } from 'react';
import type { Conversation } from './api';
import { useAsk } from './Dialogs';
import { Icon } from './icons';
import { Raccoon } from './mascot/Raccoon';

// Folders are offered as `=name`, so that no name can be mistaken for one of these.
const NEW = 'new';
const NONE = 'none';

/** Short, to leave room for the buttons: the year only shows when it is not this one. */
function when(iso: string) {
  const date = new Date(iso);
  const year = date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric';
  return date.toLocaleString([], { year, month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

interface Props {
  conversations: Conversation[];
  current: string;
  running: boolean; // The current chat is being answered.
  onOpen: (id: string) => void;
  onMove: (id: string, folder: string) => void;
  onDelete: (conversation: Conversation) => void;
  onDeleteAll: () => void;
}

export function ConversationList({ conversations, current, running, onOpen, onMove, onDelete, onDeleteAll }: Props) {
  const folders = [...new Set(conversations.map((c) => c.folder).filter(Boolean))].sort((a, b) => a.localeCompare(b));

  const [moved, setMoved] = useState(''); // Flashes where it landed.
  const ask = useAsk();

  async function move(c: Conversation, choice: string) {
    const folder =
      choice === NEW
        ? await ask({ title: 'New folder', action: 'Create and move', field: { label: 'Name', maxLength: 40 } })
        : choice === NONE ? '' : choice.slice(1);
    if (folder === null || folder === c.folder) return;
    setMoved(c.id);
    onMove(c.id, folder);
  }

  const row = (c: Conversation) => (
    <li key={c.id} className={`${c.id === current ? 'on' : ''} ${c.id === moved ? 'moved' : ''}`}>
      <button className="entry" onClick={() => onOpen(c.id)} title={c.title}>
        <span className="text">
          {c.title}
          <small>{when(c.updated_at)}</small>
        </span>
      </button>
      {/* An invisible select over the icon: the native menu also works on phones. */}
      <span className="icon-button move" title="Move to folder">
        <Icon name="folder" />
        <select value="" onChange={(e) => move(c, e.target.value)} aria-label={`Move ${c.title} to folder`}>
          <option value="" disabled>
            Move to…
          </option>
          {folders.filter((f) => f !== c.folder).map((f) => (
            <option key={f} value={`=${f}`}>
              {f}
            </option>
          ))}
          <option value={NEW}>New folder…</option>
          {c.folder && <option value={NONE}>Remove from folder</option>}
        </select>
      </span>
      <button className="icon-button" onClick={() => onDelete(c)} disabled={running && c.id === current} aria-label={`Delete ${c.title}`}>
        <Icon name="trash" />
      </button>
    </li>
  );

  if (!conversations.length)
    return (
      <div className="nap chats">
        <Raccoon mood="sleepy" />
        <p className="muted">No chats yet</p>
      </div>
    );

  return (
    <>
      <div className="list chats">
        {folders.map((folder) => {
          const inside = conversations.filter((c) => c.folder === folder);
          return (
            <details key={folder} className="folder" open>
              <summary>
                <Icon name="folder" />
                <span>{folder}</span>
                <span className="chip">{inside.length}</span>
              </summary>
              <ul>{inside.map(row)}</ul>
            </details>
          );
        })}
        <ul>{conversations.filter((c) => !c.folder).map(row)}</ul>
      </div>
      <button className="danger delete-all" onClick={onDeleteAll} disabled={running}>
        <Icon name="trash" /> Delete all chats
      </button>
    </>
  );
}
