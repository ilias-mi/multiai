/** The requests of whoever uses the page, kept up to date as the server works on them. */
import { useEffect, useState } from 'react';
import { api, type CreationRequest } from '../api';

const newest = (a: CreationRequest, b: CreationRequest) => b.created_at.localeCompare(a.created_at);

/** Waiting for the user: questions to answer, or a result to try. */
export const waiting = (r: CreationRequest) => r.status === 'needs_input' || r.status === 'ready';

export function useRequests(onError: (message: string) => void) {
  const [requests, setRequests] = useState<CreationRequest[]>([]);

  /** Takes in requests, keeping whichever copy of each changed last. */
  const merge = (incoming: CreationRequest[]) =>
    setRequests((all) => {
      const byId = new Map(all.map((r) => [r.id, r]));
      for (const r of incoming) {
        const known = byId.get(r.id);
        if (!known || known.updated_at <= r.updated_at) byId.set(r.id, r);
      }
      return [...byId.values()].sort(newest);
    });

  useEffect(() => {
    const events = new EventSource('/api/requests/events');
    // Also after a reconnect, which may have missed changes.
    events.onopen = () => api<CreationRequest[]>('/api/requests').then(merge, (e) => onError((e as Error).message));
    events.onmessage = (e) => merge([JSON.parse(e.data)]);
    return () => events.close();
  }, []);

  return { requests, update: (r: CreationRequest) => merge([r]) };
}
