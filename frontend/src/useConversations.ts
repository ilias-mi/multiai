/** The stored chats, and what can be done to them. */
import { useCallback, useState } from 'react';
import { api, type Conversation } from './api';
import { useAsk } from './Dialogs';

interface Options {
  current: string;
  onCurrentGone: () => void;
}

export function useConversations(attempt: (work: () => Promise<void>) => Promise<void>, { current, onCurrentGone }: Options) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const ask = useAsk();

  /** Returns the new list, or nothing if it could not be loaded. */
  const refreshList = useCallback(async () => {
    let list: Conversation[] | undefined;
    await attempt(async () => setConversations((list = await api<Conversation[]>('/api/conversations'))));
    return list;
  }, [attempt]);

  const remove = (c: Conversation) =>
    attempt(async () => {
      const sure = await ask({ title: 'Delete this chat?', detail: `“${c.title}” will be gone for good.`, action: 'Delete', danger: true });
      if (sure === null) return;
      await api(`/api/conversations/${c.id}`, 'DELETE');
      if (c.id === current) onCurrentGone();
      await refreshList();
    });

  const removeAll = () =>
    attempt(async () => {
      const sure = await ask({
        title: 'Delete all chats?',
        detail: `All ${conversations.length} chats, including those in folders, will be gone for good.`,
        action: 'Delete all',
        danger: true,
      });
      if (sure === null) return;
      await api('/api/conversations', 'DELETE');
      onCurrentGone();
      await refreshList();
    });

  const move = (id: string, folder: string) =>
    attempt(async () => {
      await api(`/api/conversations/${id}/folder`, 'PUT', { folder });
      await refreshList();
    });

  return { conversations, refreshList, remove, removeAll, move };
}
