/** Copies a text and says so for a moment. */
import { useState } from 'react';
import { Icon } from './icons';

export function CopyButton({ text }: { text: string }) {
  const [result, setResult] = useState<'Copied' | 'Could not copy' | null>(null);
  if (!navigator.clipboard) return null; // Only there on https and localhost.

  async function copy() {
    setResult(await navigator.clipboard.writeText(text).then(() => 'Copied' as const, () => 'Could not copy' as const));
    setTimeout(() => setResult(null), 1500);
  }

  return (
    <button className="icon-button copy" data-done={result === 'Copied' || undefined} onClick={copy} aria-label="Copy reply" title="Copy">
      <Icon name={result === 'Copied' ? 'check' : 'copy'} />
      <span role="status">{result}</span>
    </button>
  );
}
