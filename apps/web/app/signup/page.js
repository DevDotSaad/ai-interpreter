'use client';

import Link from 'next/link';
import { useState } from 'react';
import { supabaseBrowser } from '../../lib/supabase-browser';

/**
 * Account creation lives on the web, as it did in the earlier project this
 * team shipped.
 *
 * The overlay's own sign-up form is gone: it opens this page in the browser
 * instead. An installed desktop app that can create accounts has to carry its
 * own validation, its own confirmation-email handling and its own error states
 * for something a person does exactly once.
 */
export default function Signup() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setMsg(null);
    const sb = supabaseBrowser();
    if (!sb) { setBusy(false); return setMsg({ bad: true, text: 'Sign-up is not configured on this deployment.' }); }
    const { data, error } = await sb.auth.signUp({ email, password });
    setBusy(false);
    if (error) return setMsg({ bad: true, text: error.message });
    if (data?.session) { window.location.href = '/dashboard'; return; }
    setMsg({ bad: false, text: `Check ${email} for a confirmation link, then sign in — here or in the app.` });
  }

  return (
    <div style={{ maxWidth: 380, margin: '0 auto' }}>
      <div className="page-head" style={{ textAlign: 'center' }}>
        <h1>Create an account</h1>
        <p className="sub">The same account the desktop app signs in with.</p>
      </div>
      <form className="panel" onSubmit={submit}>
        <label className="tile-label" htmlFor="email">Email</label>
        <input id="email" type="email" autoComplete="username" value={email}
               onChange={(e) => setEmail(e.target.value)} required
               style={{ margin: 'var(--s2) 0 var(--s4)' }} />
        <label className="tile-label" htmlFor="pw">Password</label>
        <input id="pw" type="password" autoComplete="new-password" minLength={8}
               value={password} onChange={(e) => setPassword(e.target.value)} required
               style={{ margin: 'var(--s2) 0 var(--s4)' }} />
        <button className="primary" type="submit" disabled={busy} style={{ width: '100%' }}>
          {busy ? 'Creating…' : 'Create account'}
        </button>
        {msg && <p className={`note ${msg.bad ? 'bad' : ''}`} style={{ marginTop: 'var(--s3)' }}>{msg.text}</p>}
      </form>
      <p className="note" style={{ textAlign: 'center', marginTop: 'var(--s4)' }}>
        Already have one? <Link href="/login">Sign in</Link>
      </p>
    </div>
  );
}
