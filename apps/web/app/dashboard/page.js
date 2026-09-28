'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { supabaseBrowser } from '../../lib/supabase-browser';
import { PLANS, DEFAULT_PLAN } from '../../lib/plans';
import { minutes, duration, pair, shortDate, thisMonth } from '../../lib/format';

/**
 * PRD §10: "/dashboard - plan, usage, download, recent sessions."
 *
 * One number leads, because there is one number that matters: conversation
 * minutes against the allowance. Everything else is a fact on a line, not a
 * card competing for the same attention.
 *
 * That number is session_seconds - the time the customer was on a call.
 * billable_seconds, the audio the pipeline actually processed, is the internal
 * cost figure and appears nowhere here. ADR 0005.
 */

function Ring({ used, allowance }) {
  const size = 160, stroke = 12, r = (size - stroke) / 2;
  const circumference = 2 * Math.PI * r;
  const frac = allowance > 0 ? Math.min(1, used / allowance) : 0;
  const over = used > allowance;
  // The arc is the allowance consumed. Deliberately NOT the accent - that is
  // reserved for the primary action and the active nav rule, and a statistic is
  // neither. Over the allowance the whole ring turns and the line beside it says
  // by how much: a ring that silently caps at full would hide the one state
  // worth noticing.
  const colour = over ? 'var(--bad)' : frac > 0.8 ? 'var(--warn)' : 'var(--fg)';
  const shown = used > 0 && used < 1 ? '<1' : Math.round(used);
  return (
    <div className="ring" role="img"
         aria-label={`${Math.round(used)} of ${allowance} conversation minutes used`}>
      <svg width={size} height={size}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none"
                stroke="var(--line)" strokeWidth={stroke} />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none"
                stroke={colour} strokeWidth={stroke} strokeLinecap="round"
                strokeDasharray={`${circumference * frac} ${circumference}`} />
      </svg>
      <div className="inside">
        <div className="n tnum">{shown}</div>
        <div className="u">of {allowance} min</div>
      </div>
    </div>
  );
}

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
                + 'utterances_in,utterances_out,processing_mode,started_at')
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
          <Link href="/login">Sign in</Link> to see your usage. Nothing said on a call
          is stored here — only how long you spoke, and in which languages.
        </p>
      </div>
    );
  }

  const plan = PLANS[DEFAULT_PLAN];
  const used = state.rows.reduce((a, r) => a + minutes(r.session_seconds), 0);
  const left = Math.max(0, plan.minutes - used);
  const segments = state.rows.reduce((a, r) => a + (r.utterances_in || 0) + (r.utterances_out || 0), 0);
  const allLocal = state.rows.every((r) => (r.processing_mode || 'local') === 'local');

  return (
    <>
      <div className="page-head">
        <h1>Dashboard</h1>
        <p className="sub">{period.label} · {state.email}</p>
      </div>

      {state.status === 'error' && <p className="note bad">Could not load usage: {state.error}</p>}

      <section className="card">
        <div className="hero">
          <Ring used={used} allowance={plan.minutes} />
          <div className="hero-side">
            <h2>
              {used > plan.minutes
                ? `${Math.round(used - plan.minutes)} minutes over`
                : `${Math.round(left)} minutes left this month`}
            </h2>
            <p>
              Conversation minutes are the time you spent on calls with the
              interpreter running. You are on the {plan.name} plan
              ({plan.price}) — <Link href="/billing">change plan</Link>.
            </p>
          </div>
        </div>

        <div className="stats">
          <div className="stat">
            <div className="k">Plan</div>
            <div className="v">{plan.name}</div>
            <div className="n">{plan.price}</div>
          </div>
          <div className="stat">
            <div className="k">Calls</div>
            <div className="v tnum">{state.rows.length}</div>
            <div className="n">{segments} segment{segments === 1 ? '' : 's'} translated</div>
          </div>
          <div className="stat">
            <div className="k">Processing</div>
            <div className="v">{allLocal ? 'On device' : 'Mixed'}</div>
            <div className="n">{allLocal ? 'nothing left this machine' : 'some calls used the cloud'}</div>
          </div>
        </div>
      </section>

      <div className="table-head">
        <h2>Recent calls</h2>
        <span className="spacer" />
        <Link href="/usage">All usage</Link>
      </div>
      {state.rows.length === 0 ? (
        <p className="empty">
          No calls yet this month. <Link href="/download">Get the app</Link> and press
          Start on your next one.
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
                <td className="tnum">{shortDate(r.started_at)}</td>
                <td>{pair(r.source_lang, r.target_lang)}</td>
                <td><span className="chip">{r.direction}</span></td>
                <td className="num tnum">{duration(r.session_seconds)}</td>
                <td className="num tnum">{(r.utterances_in || 0) + (r.utterances_out || 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <div className="table-head"><h2>Get the app</h2></div>
      <p className="note" style={{ marginBottom: 'var(--s4)', maxWidth: '54ch' }}>
        Windows 10 or 11. Everything runs on your machine — no audio and no
        transcript ever reaches a server.
      </p>
      <div style={{ display: 'flex', gap: 'var(--s4)', alignItems: 'center', flexWrap: 'wrap' }}>
        <Link href="/download"><button className="primary">Download for Windows</button></Link>
        <span className="note">Installer available at launch.</span>
      </div>
    </>
  );
}
