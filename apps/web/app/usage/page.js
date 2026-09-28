'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { supabaseBrowser } from '../../lib/supabase-browser';
import { PLANS, DEFAULT_PLAN } from '../../lib/plans';
import { minutes, duration, pair, shortDate, thisMonth } from '../../lib/format';

/**
 * PRD §10: "/usage - minute usage and processing mode breakdown."
 *
 * Conversation minutes throughout (session_seconds), same as the dashboard.
 * The processing-mode split is the one the PRD asks for; with the fully-local
 * stack it is 100% local today, and showing that explicitly is the point - it
 * is what both the privacy claim and the zero cost rest on.
 */
export default function Usage() {
  const [state, setState] = useState({ status: 'loading', rows: [] });
  const [months, setMonths] = useState(1);
  const period = thisMonth();

  useEffect(() => {
    const sb = supabaseBrowser();
    (async () => {
      const { data: auth } = await sb.auth.getUser();
      if (!auth?.user) return setState({ status: 'anon', rows: [] });
      const since = new Date();
      since.setMonth(since.getMonth() - (months - 1));
      since.setDate(1); since.setHours(0, 0, 0, 0);
      const { data, error } = await sb
        .from('usage_records')
        .select('session_id,direction,source_lang,target_lang,session_seconds,'
                + 'utterances_in,utterances_out,processing_mode,started_at')
        .gte('started_at', since.toISOString())
        .order('started_at', { ascending: false });
      if (error) return setState({ status: 'error', rows: [], error: error.message });
      setState({ status: 'ok', rows: data || [] });
    })();
  }, [months]);

  if (state.status === 'loading') return <p className="note">Loading…</p>;
  if (state.status === 'anon') {
    return (
      <div className="page-head">
        <h1>Usage</h1>
        <p className="sub"><Link href="/login">Sign in</Link> to see your usage.</p>
      </div>
    );
  }

  const rows = state.rows;
  const plan = PLANS[DEFAULT_PLAN];
  const inPeriod = rows.filter((r) => r.started_at >= period.start && r.started_at < period.end);
  const usedThisMonth = inPeriod.reduce((a, r) => a + minutes(r.session_seconds), 0);
  const total = rows.reduce((a, r) => a + minutes(r.session_seconds), 0);
  const show = (m) => (m > 0 && m < 1 ? '<1' : Math.round(m));

  const byMode = {};
  for (const r of rows) {
    const k = r.processing_mode || 'local';
    byMode[k] = byMode[k] || { mins: 0, calls: 0 };
    byMode[k].mins += minutes(r.session_seconds);
    byMode[k].calls += 1;
  }
  const byPair = {};
  for (const r of rows) {
    const k = `${r.source_lang || '?'}|${r.target_lang || '?'}`;
    byPair[k] = byPair[k] || { mins: 0, calls: 0, from: r.source_lang, to: r.target_lang };
    byPair[k].mins += minutes(r.session_seconds);
    byPair[k].calls += 1;
  }
  const pairs = Object.values(byPair).sort((a, b) => b.mins - a.mins);

  return (
    <>
      <div className="page-head">
        <h1>Usage</h1>
        <p className="sub">
          Conversation minutes — the time you were on a call. Nothing said on
          those calls is stored.
        </p>
      </div>

      {state.status === 'error' && <p className="note bad">Could not load: {state.error}</p>}

      <section className="stats" style={{ borderTop: 0, paddingTop: 0, marginTop: 0 }}>
        <div className="stat">
          <div className="k">This month</div>
          <div className="v tnum">{show(usedThisMonth)} <span style={{ color: 'var(--muted)', fontWeight: 400 }}>/ {plan.minutes}</span></div>
          <div className="n">{period.label} on the {plan.name} plan</div>
        </div>
        <div className="stat">
          <div className="k">Calls shown</div>
          <div className="v tnum">{rows.length}</div>
          <div className="n">{show(total)} minutes in total</div>
        </div>
        <div className="stat">
          <div className="k">Longest call</div>
          <div className="v tnum">
            {rows.length ? duration(Math.max(...rows.map((r) => r.session_seconds || 0))) : '—'}
          </div>
          <div className="n">across the period shown</div>
        </div>
      </section>

      <div className="table-head"><h2>Processing mode</h2></div>
      <table>
        <thead><tr><th>Mode</th><th className="num">Calls</th><th className="num">Minutes</th><th className="num">Share</th></tr></thead>
        <tbody>
          {Object.entries(byMode).map(([mode, v]) => (
            <tr key={mode}>
              <td><span className="chip">{mode}</span></td>
              <td className="num tnum">{v.calls}</td>
              <td className="num tnum">{show(v.mins)}</td>
              <td className="num tnum">{total ? Math.round((v.mins / total) * 100) : 0}%</td>
            </tr>
          ))}
          {Object.keys(byMode).length === 0 && <tr><td colSpan={4} className="empty">Nothing yet.</td></tr>}
        </tbody>
      </table>
      <p className="note" style={{ marginTop: 'var(--s4)', maxWidth: '62ch' }}>
        On-device processing costs nothing to run and sends nothing anywhere.
        Cloud minutes would appear here if a call ever fell back to one.
      </p>

      <div className="table-head"><h2>Languages</h2></div>
      <table>
        <thead><tr><th>Pair</th><th className="num">Calls</th><th className="num">Minutes</th></tr></thead>
        <tbody>
          {pairs.map((p) => (
            <tr key={`${p.from}-${p.to}`}>
              <td>{pair(p.from, p.to)}</td>
              <td className="num tnum">{p.calls}</td>
              <td className="num tnum">{show(p.mins)}</td>
            </tr>
          ))}
          {pairs.length === 0 && <tr><td colSpan={3} className="empty">Nothing yet.</td></tr>}
        </tbody>
      </table>

      <div className="table-head">
        <h2>Every call</h2>
        <span className="spacer" />
        <select value={months} onChange={(e) => setMonths(Number(e.target.value))}
                style={{ width: 'auto', fontSize: 13, padding: 'var(--s1) var(--s3)' }}>
          <option value={1}>This month</option>
          <option value={3}>Last 3 months</option>
          <option value={12}>Last 12 months</option>
        </select>
      </div>
      {rows.length === 0 ? (
        <p className="empty">No calls in this period.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>When</th><th>Languages</th><th>Direction</th><th>Mode</th>
              <th className="num">Length</th><th className="num">Segments</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.session_id}>
                <td className="tnum">{shortDate(r.started_at)}</td>
                <td>{pair(r.source_lang, r.target_lang)}</td>
                <td><span className="chip">{r.direction}</span></td>
                <td><span className="chip">{r.processing_mode || 'local'}</span></td>
                <td className="num tnum">{duration(r.session_seconds)}</td>
                <td className="num tnum">{(r.utterances_in || 0) + (r.utterances_out || 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
