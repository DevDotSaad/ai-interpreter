'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { supabaseBrowser } from '../../lib/supabase-browser';
import { PLANS, DEFAULT_PLAN } from '../../lib/plans';
import { minutes, duration, pair, shortDate, thisMonth } from '../../lib/format';

/**
 * PRD §10: "/dashboard - plan, usage, download, recent sessions."
 *
 * Every figure a customer sees is CONVERSATION MINUTES, which is
 * session_seconds: the time they were actually on a call. billable_seconds -
 * the audio the pipeline processed - is the internal cost number and is not
 * shown here at all. A 79-second call that processed 1.8 seconds of speech is
 * 1 minute to the person who was on it, and pretending otherwise would make
 * the number unrecognisable. ADR 0005.
 */
export default function Dashboard() {
  const [state, setState] = useState({ status: 'loading', rows: [], email: null });
  const period = thisMonth();

  useEffect(() => {
    const sb = supabaseBrowser();
    (async () => {
      const { data: auth } = await sb.auth.getUser();
      if (!auth?.user) return setState({ status: 'anon', rows: [], email: null });
      // RLS scopes this to the caller; there is no user filter to forget.
      const { data, error } = await sb
        .from('usage_records')
        .select('session_id,direction,source_lang,target_lang,session_seconds,'
                + 'utterances_in,utterances_out,provider,started_at')
        .gte('started_at', period.start)
        .lt('started_at', period.end)
        .order('started_at', { ascending: false });
      if (error) return setState({ status: 'error', rows: [], email: auth.user.email, error: error.message });
      setState({ status: 'ok', rows: data || [], email: auth.user.email });
    })();
  }, [period.start, period.end]);

  if (state.status === 'loading') return <p className="note">Loading…</p>;
  if (state.status === 'anon') {
    return (
      <div className="page-head">
        <h1>Dashboard</h1>
        <p className="sub">
          <Link href="/login">Sign in</Link> to see your usage. Nothing you say on a
          call is ever stored here — only how long you spoke and in which languages.
        </p>
      </div>
    );
  }

  const plan = PLANS[DEFAULT_PLAN];
  const used = state.rows.reduce((a, r) => a + minutes(r.session_seconds), 0);
  const pct = Math.min(100, (used / plan.minutes) * 100);
  const level = pct >= 100 ? 'over' : pct >= 80 ? 'warn' : '';
  const segments = state.rows.reduce((a, r) => a + (r.utterances_in || 0) + (r.utterances_out || 0), 0);

  return (
    <>
      <div className="page-head">
        <h1>Dashboard</h1>
        <p className="sub">{period.label} · {state.email}</p>
      </div>

      {state.status === 'error' && (
        <p className="note bad">Could not load usage: {state.error}</p>
      )}

      <div className="grid tiles" style={{ marginBottom: 'var(--s6)' }}>
        <div className="panel">
          <div className="tile-label">Conversation minutes</div>
          <div className="tile-value">
            {used < 1 && used > 0 ? '<1' : Math.round(used)}
            <span style={{ fontSize: 15, color: 'var(--muted)', fontWeight: 400 }}> / {plan.minutes}</span>
          </div>
          <div className={`meter ${level}`}><div style={{ width: `${pct}%` }} /></div>
          <div className="tile-note">
            {Math.max(0, Math.round(plan.minutes - used))} minutes left this month
          </div>
        </div>

        <div className="panel">
          <div className="tile-label">Plan</div>
          <div className="tile-value">{plan.name}</div>
          <div className="tile-note">{plan.price} · <Link href="/billing">Change plan</Link></div>
        </div>

        <div className="panel">
          <div className="tile-label">Calls</div>
          <div className="tile-value">{state.rows.length}</div>
          <div className="tile-note">{segments} segment{segments === 1 ? '' : 's'} translated</div>
        </div>

        <div className="panel">
          <div className="tile-label">Processing</div>
          <div className="tile-value">On device</div>
          <div className="tile-note">
            Nothing left this machine, so these minutes cost nothing to run.
          </div>
        </div>
      </div>

      <div className="panel" style={{ marginBottom: 'var(--s6)' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', marginBottom: 'var(--s4)' }}>
          <h2 style={{ margin: 0, fontSize: 17 }}>Recent sessions</h2>
          <span className="spacer" style={{ flex: 1 }} />
          <Link href="/usage" className="note">All usage →</Link>
        </div>
        {state.rows.length === 0 ? (
          <p className="empty">
            No calls yet this month.<br />
            <Link href="/download">Get the app</Link> and press Start on your next call.
          </p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>When</th><th>Languages</th><th>Direction</th>
                <th className="num">Length</th><th className="num">Segments</th>
              </tr>
            </thead>
            <tbody>
              {state.rows.slice(0, 6).map((r) => (
                <tr key={r.session_id}>
                  <td>{shortDate(r.started_at)}</td>
                  <td>{pair(r.source_lang, r.target_lang)}</td>
                  <td><span className="pill">{r.direction}</span></td>
                  <td className="num">{duration(r.session_seconds)}</td>
                  <td className="num">{(r.utterances_in || 0) + (r.utterances_out || 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="panel">
        <div className="tile-label">Get the app</div>
        <p className="note" style={{ marginTop: 'var(--s2)' }}>
          Windows 10 or 11. Everything runs on your machine — no audio or
          transcript ever reaches a server.
        </p>
        <Link href="/download"><button className="primary" style={{ marginTop: 'var(--s3)' }}>
          Download for Windows
        </button></Link>
      </div>
    </>
  );
}
