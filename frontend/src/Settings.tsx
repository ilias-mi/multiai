import { useState, type FormEvent } from 'react';
import { api, type AppSettings } from './api';
import { Icon } from './icons';
import { ThemePicker } from './themes/ThemePicker';

export function Settings({ value, onClose, onSaved }: { value: AppSettings; onClose: () => void; onSaved: () => Promise<void> }) {
  const [form, setForm] = useState(value);
  const [error, setError] = useState('');
  const update = (fields: Partial<AppSettings>) => setForm((f) => ({ ...f, ...fields }));

  async function save(event: FormEvent) {
    event.preventDefault();
    try {
      await api('/api/settings', 'PUT', form);
      await onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <dialog ref={(d) => void (d && !d.open && d.showModal())} onClose={onClose} aria-label="Settings">
      <form className="card" onSubmit={save}>
        <div className="row between">
          <h2>Settings</h2>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close">
            <Icon name="close" />
          </button>
        </div>
        {/* A browser preference: it applies at once, without Save. */}
        <ThemePicker />
        <label>
          Default model
          <input required pattern="claude-[a-z0-9\-]+" value={form.model} onChange={(e) => update({ model: e.target.value })} />
        </label>
        <label>
          Effort
          <select value={form.effort} onChange={(e) => update({ effort: e.target.value as AppSettings['effort'] })}>
            <option>low</option>
            <option>medium</option>
            <option>high</option>
          </select>
        </label>
        <div className="row">
          <button className="primary">Save</button>
          {error && <span className="error" role="alert">{error}</span>}
        </div>
      </form>
    </dialog>
  );
}
