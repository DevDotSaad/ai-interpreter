'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { supabaseBrowser } from '../../lib/supabase-browser';
import { PLANS, DEFAULT_PLAN } from '../../lib/plans';
import { minutes, duration, pair, shortDate, thisMonth } from '../../lib/format';

/**
 * PRD §10: "/usage - minute usage and processing mode breakdown."
 *
 * Conversation minutes throughout, same as the dashboard. The processing-mode
 * split is the one the PRD asks for (local vs cloud); with the fully-local
 * stack it is 100% local today, and showing that explicitly is the point -
 * it is what the privacy claim and the zero cost both rest on.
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
                + 'utterances_in,utterances_out,provider,processing_mode,device,started_at')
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

  // The PRD's "processing mode breakdown". Grouped rather than assumed: the
  // day a cloud fallback runs, this table is what shows it happened.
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

      <div className="grid tiles" style={{ marginBottom: 'var(--s6)' }}>
        <div className="panel">
          <div className="tile-label">This month</div>
          <div className="tile-value">
            {usedThisMonth < 1 && usedThisMonth > 0 ? '<1' : Math.round(usedThisMonth)}
            <span style={{ fontSize: 15, color: 'var(--muted)', fontWeight: 400 }}> / {plan.minutes}</span>
          </div>
          <div className="tile-note">{period.label} on the {plan.name} plan</div>
        </div>
        <div className="panel">
          <div className="tile-label">Calls shown</div>
          <div className="tile-value">{rows.length}</div>
          <div className="tile-note">{Math.round(total)} minutes in total</div>
        </div>
        <div className="panel">
          <div className="tile-label">Longest call</div>
          <div className="tile-value">
            {rows.length ? duration(Math.max(...rows.map((r) => r.session_seconds || 0))) : '—'}
          </div>
          <div className="tile-note">across the period shown</div>
        </div>
      </div>

      <div className="panel" style={{ marginBottom: 'var(--s6)' }}>
        <h2 style={{ margin: '0 0 var(--s4)', fontSize: 17 }}>Processing mode</h2>
        <table>
          <thead><tr><th>Mode</th><th className="num">Calls</th><th className="num">Minutes</th><th className="num">Share</th></tr></thead>
          <tbody>
            {Object.entries(byMode).map(([mode, v]) => (
              <tr key={mode}>
                <td><span className={`pill ${mode === 'local' ? 'local' : ''}`}>{mode}</span></td>
                <td className="num">{v.calls}</td>
                <td className="num">{v.mins < 1 ? '<1' : Math.round(v.mins)}</td>
                <td className="num">{total ? Math.round((v.mins / total) * 100) : 0}%</td>
              </tr>
            ))}
            {Object.keys(byMode).length === 0 && (
              <tr><td colSpan={4} className="empty">Nothing yet.</td></tr>
            )}
          </tbody>
        </table>
        <p className="note" style={{ marginTop: 'var(--s3)' }}>
          On-device processing costs nothing to run and sends nothing anywhere.
          Cloud minutes would appear here if a call ever fell back to one.
        </p>
      </div>

      <div className="panel" style={{ marginBottom: 'var(--s6)' }}>
        <h2 style={{ margin: '0 0 var(--s4)', fontSize: 17 }}>Languages</h2>
        <table>
          <thead><tr><th>Pair</th><th className="num">Calls</th><th className="num">Minutes</th></tr></thead>
          <tbody>
            {pairs.map((p) => (
              <tr key={`${p.from}-${p.to}`}>
                <td>{pair(p.from, p.to)}</td>
                <td className="num">{p.calls}</td>
                <td className="num">{p.mins < 1 ? '<1' : Math.round(p.mins)}</td>
              </tr>
            ))}
            {pairs.length === 0 && <tr><td colSpan={3} className="empty">Nothing yet.</td></tr>}
          </tbody>
        </table>
      </div>

      <div className="panel">
        <div style={{ display: 'flex', alignItems: 'baseline', marginBottom: 'var(--s4)' }}>
          <h2 style={{ margin: 0, fontSize: 17 }}>Every call</h2>
          <span style={{ flex: 1 }} />
          <select value={months} onChange={(e) => setMonths(Number(e.target.value))}
                  style={{ font: 'inherit', fontSize: 13, padding: '4px 8px',
                           background: 'var(--input)', color: 'var(--fg)',
                           border: '1px solid var(--line)', borderRadius: 'var(--r1)' }}>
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
                  <td>{shortDate(r.started_at)}</td>
                  <td>{pair(r.source_lang, r.target_lang)}</td>
                  <td><span className="pill">{r.direction}</span></td>
                  <td><span className={`pill ${r.processing_mode === 'local' ? 'local' : ''}`}>
                    {r.processing_mode || 'local'}</span></td>
                  <td className="num">{duration(r.session_seconds)}</td>
                  <td className="num">{(r.utterances_in || 0) + (r.utterances_out || 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
