// Customers are sold CONVERSATION MINUTES, which is session_seconds - the time
// they were actually on a call. billable_seconds (audio the pipeline processed)
// is the internal cost number and never appears in customer-facing figures.
// ADR 0005 has the reasoning.

export function minutes(seconds) {
  return (Number(seconds) || 0) / 60;
}

/** "1h 04m" / "12m" / "48s" - for a duration someone reads, not a total. */
export function duration(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`;
}

export function shortDate(iso) {
  try {
    return new Date(iso).toLocaleString(undefined, {
      day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
    });
  } catch { return ''; }
}

const NAMES = { en: 'English', fr: 'French', es: 'Spanish', de: 'German',
                pt: 'Portuguese', hi: 'Hindi', ar: 'Arabic', ur: 'Urdu',
                zh: 'Chinese' };
export function pair(from, to) {
  if (!from || !to) return '—';
  return `${NAMES[from] || from.toUpperCase()} → ${NAMES[to] || to.toUpperCase()}`;
}

/** First and last moment of the current calendar month, as ISO strings. */
export function thisMonth(now = new Date()) {
  const start = new Date(now.getFullYear(), now.getMonth(), 1);
  const end = new Date(now.getFullYear(), now.getMonth() + 1, 1);
  return { start: start.toISOString(), end: end.toISOString(),
           label: start.toLocaleString(undefined, { month: 'long', year: 'numeric' }) };
}
