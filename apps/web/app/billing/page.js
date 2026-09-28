'use client';

import { useEffect, useState } from 'react';
import { supabaseBrowser } from '../../lib/supabase-browser';
import { PLANS, DEFAULT_PLAN } from '../../lib/plans';
import { minutes, thisMonth } from '../../lib/format';

/**
 * PRD §10: "/billing - subscription, invoices, top-ups."
 *
 * There is no subscriptions table, no Stripe customer and no webhook, so there
 * is nothing here that could change a plan. The button says so instead of
 * pretending: a disabled control with a reason is honest, a live-looking one
 * that fails is not. ADR 0005 records the gap.
 *
 * Prices and minute allowances are PRD §12 verbatim - not rounded, not invented.
 */
export default function Billing() {
  const [used, setUsed] = useState(null);
  const period = thisMonth();
  const current = PLANS[DEFAULT_PLAN];

  useEffect(() => {
    const sb = supabaseBrowser();
    (async () => {
      const { data: auth } = await sb.auth.getUser();
      if (!auth?.user) return setUsed(undefined);
      const { data } = await sb.from('usage_records').select('session_seconds')
        .gte('started_at', period.start).lt('started_at', period.end);
      setUsed((data || []).reduce((a, r) => a + minutes(r.session_seconds), 0));
    })();
  }, [period.start, period.end]);

  return (
    <>
      <div className="page-head">
        <h1>Billing</h1>
        <p className="sub">Your plan and what it includes. {period.label}.</p>
      </div>

      <section className="card">
        <div className="stats" style={{ borderTop: 0, paddingTop: 0, marginTop: 0 }}>
          <div className="stat">
            <div className="k">Current plan</div>
            <div className="v">{current.name}</div>
            <div className="n">{current.price}</div>
          </div>
          <div className="stat">
            <div className="k">Included</div>
            <div className="v tnum">{current.minutes}</div>
            <div className="n">conversation minutes a month</div>
          </div>
          <div className="stat">
            <div className="k">Used this month</div>
            <div className="v tnum">{used == null ? '—' : (used < 1 && used > 0 ? '<1' : Math.round(used))}</div>
            <div className="n">{used == null ? 'loading' : 'conversation minutes'}</div>
          </div>
        </div>
        <div style={{ marginTop: 'var(--s6)', display: 'flex', alignItems: 'center', gap: 'var(--s4)', flexWrap: 'wrap' }}>
          <button className="primary" disabled title="Billing opens at launch">Change plan</button>
          <span className="note">Billing opens at launch.</span>
        </div>
      </section>

      <div className="table-head"><h2>Plans</h2></div>
      <table>
        <thead>
          <tr>
            <th>Plan</th><th className="num">Price</th>
            <th className="num">Conversation minutes</th><th>What it includes</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(PLANS).map(([key, p]) => (
            <tr key={key}>
              <td>
                {p.name}
                {key === DEFAULT_PLAN && <span className="chip" style={{ marginLeft: 'var(--s2)' }}>current</span>}
              </td>
              <td className="num tnum">{p.price}</td>
              <td className="num tnum">{p.minutes}</td>
              <td className="note">{p.includes}</td>
            </tr>
          ))}
          <tr>
            <td>Teams</td>
            <td className="num">Later</td>
            <td className="num">—</td>
            <td className="note">Per-seat or shared pool, admin, centralised billing, team controls.</td>
          </tr>
        </tbody>
      </table>

      <p className="note" style={{ marginTop: 'var(--s6)', maxWidth: '64ch' }}>
        Prices are provisional, as the product brief states: the real cost per
        conversation minute is calculated before launch and these are the
        starting hypothesis. Calls interpreted on your own machine cost nothing
        to run, which is why the free allowance is generous.
      </p>
    </>
  );
}
