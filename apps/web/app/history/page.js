'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { supabaseBrowser } from '../../lib/supabase-browser';
import { duration, pair, shortDate } from '../../lib/format';

/**
 * PRD §10: "/history - optional transcript history." §8: "Date, duration,
 * languages, transcript (only if enabled)."
 *
 * The transcript is the point, so this page changes texture: paper rather than
 * dashboard, serif rather than the UI face. A record of what someone said is a
 * document and should read like one.
 *
 * What it can honestly show today is the first half of that: date, duration,
 * languages. NOTHING said on a call is stored anywhere - ADR 0004 put it in the
 * schema and a test fails if a content field ever appears in a usage record.
 * So each card says so in as many words rather than leaving an empty space that
 * looks like a loading bug.
 */
export default function History() {
  const [state, setState] = useState({ status: 'loading', rows: [] });

  useEffect(() => {
    const sb = supabaseBrowser();
    (async () => {
      const { data: auth } = await sb.auth.getUser();
      if (!auth?.user) return setState({ status: 'anon', rows: [] });
      const { data, error } = await sb
        .from('usage_records')
        .select('session_id,direction,source_lang,target_lang,session_seconds,'
                + 'utterances_in,utterances_out,started_at')
        .order('started_at', { ascending: false })
        .limit(40);
      if (error) return setState({ status: 'error', rows: [], error: error.message });
      setState({ status: 'ok', rows: data || [] });
    })();
  }, []);

  if (state.status === 'loading') return <p className="note">Loading…</p>;
  if (state.status === 'anon') {
    return (
      <div className="page-head">
        <h1>History</h1>
        <p className="sub"><Link href="/login">Sign in</Link> to see your calls.</p>
      </div>
    );
  }

  return (
    <>
      <div className="page-head">
        <h1>History</h1>
        <p className="sub">
          What you have interpreted, and for how long. Transcripts are off by
          default and are not stored on our side at all.
        </p>
      </div>

      {state.status === 'error' && <p className="note bad">Could not load: {state.error}</p>}

      {state.rows.length === 0 ? (
        <p className="empty">No calls recorded yet.</p>
      ) : (
        state.rows.map((r) => {
          const segments = (r.utterances_in || 0) + (r.utterances_out || 0);
          return (
            <article className="paper" key={r.session_id}>
              <div className="meta">
                <span><b>{shortDate(r.started_at)}</b></span>
                <span>{pair(r.source_lang, r.target_lang)}</span>
                <span>{r.direction}</span>
                <span>{duration(r.session_seconds)}</span>
                <span>{segments} segment{segments === 1 ? '' : 's'}</span>
              </div>
              <p className="none">
                No transcript kept for this call — the words were translated on
                your machine and never left it.
              </p>
            </article>
          );
        })
      )}

      <p className="note" style={{ marginTop: 'var(--s7)', maxWidth: '58ch' }}>
        Turning transcripts on will store them against your account so they can
        appear here. Until that setting exists, a call leaves nothing behind but
        the line above: when it happened, which languages, and how long.
      </p>
    </>
  );
}
