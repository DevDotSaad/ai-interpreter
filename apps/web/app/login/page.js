'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { supabaseBrowser } from '../../lib/supabase-browser';

// Sign-in only for now. Account creation from the web lands in STEP 4, at which
// point the overlay's in-gate sign-up form comes out and links here instead.
export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setMsg(null);
    const { error } = await supabaseBrowser().auth.signInWithPassword({ email, password });
    setBusy(false);
    if (error) return setMsg({ bad: true, text: error.message });
    router.push('/dashboard');
    router.refresh();
  }

  return (
    <div style={{ maxWidth: 380, margin: '0 auto' }}>
      <div className="page-head" style={{ textAlign: 'center' }}>
        <h1>Sign in</h1>
        <p className="sub">The same account the desktop app uses.</p>
      </div>
      <form className="panel" onSubmit={submit}>
        <label className="tile-label" htmlFor="email">Email</label>
        <input id="email" type="email" autoComplete="username" value={email}
               onChange={(e) => setEmail(e.target.value)} required
               style={{ margin: 'var(--s2) 0 var(--s4)' }} />
        <label className="tile-label" htmlFor="pw">Password</label>
        <input id="pw" type="password" autoComplete="current-password" value={password}
               onChange={(e) => setPassword(e.target.value)} required
               style={{ margin: 'var(--s2) 0 var(--s4)' }} />
        <button className="primary" type="submit" disabled={busy} style={{ width: '100%' }}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
        {msg && <p className={`note ${msg.bad ? 'bad' : ''}`} style={{ marginTop: 'var(--s3)' }}>{msg.text}</p>}
      </form>
      <p className="note" style={{ textAlign: 'center', marginTop: 'var(--s4)' }}>
        Your calls are interpreted on your own machine. This account records how
        long you spoke, never what was said.
      </p>
    </div>
  );
}
