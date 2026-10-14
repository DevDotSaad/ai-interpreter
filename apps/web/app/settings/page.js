'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { supabaseBrowser } from '../../lib/supabase-browser';

/**
 * PRD §10: "/settings - privacy, language defaults, account preferences."
 *
 * No transcript toggle. Storing transcripts would mean putting conversation
 * content in the database, which ADR 0003 and 0004 exist to avoid, and that
 * decision has not been taken. It is in DEFERRED.md rather than half-built here
 * as a switch that does nothing.
 *
 * Display name and default languages live in this browser, not on an account:
 * there is no profile table yet, and the page says so rather than implying the
 * settings follow you to another computer.
 */
const LANGS = [
  ['en', 'English'], ['fr', 'French'], ['es', 'Spanish'], ['de', 'German'],
  ['pt', 'Portuguese'], ['ar', 'Arabic'], ['hi', 'Hindi'], ['ur', 'Urdu'],
];

const ghost = {
  background: 'var(--card)', border: '1px solid var(--line)', color: 'var(--fg)',
  borderRadius: 'var(--r1)', padding: 'var(--s3) var(--s5)',
  font: 'inherit', fontSize: 14, cursor: 'pointer',
};

export default function SettingsPage() {
  const [email, setEmail] = useState(undefined);
  const [name, setName] = useState('');
  const [theirs, setTheirs] = useState('fr');
  const [yours, setYours] = useState('en');
  const [dark, setDark] = useState(false);
  const [saved, setSaved] = useState(false);
  const router = useRouter();

  useEffect(() => {
    try {
      setName(localStorage.getItem('display-name') || '');
      setTheirs(localStorage.getItem('lang-theirs') || 'fr');
      setYours(localStorage.getItem('lang-yours') || 'en');
      setDark(localStorage.getItem('web-theme') === 'dark');
    } catch (e) { /* private mode */ }
    supabaseBrowser().auth.getUser()
      .then(({ data }) => setEmail(data?.user?.email || null))
      .catch(() => setEmail(null));
  }, []);

  function save() {
    try {
      localStorage.setItem('display-name', name);
      localStorage.setItem('lang-theirs', theirs);
      localStorage.setItem('lang-yours', yours);
    } catch (e) { /* private mode */ }
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
  }

  function setTheme(next) {
    setDark(next);
    if (next) document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    try { localStorage.setItem('web-theme', next ? 'dark' : 'light'); } catch (e) {}
  }

  async function signOut() {
    await supabaseBrowser().auth.signOut();
    router.push('/login');
    router.refresh();
  }

  if (email === undefined) return <p className="note">Loading…</p>;
  if (!email) {
    return (
      <div className="page-head">
        <h1>Settings</h1>
        <p className="sub"><Link href="/login">Sign in</Link> to change your settings.</p>
      </div>
    );
  }

  return (
    <>
      <div className="page-head">
        <h1>Settings</h1>
        <p className="sub">Preferences for this browser, and your account.</p>
      </div>

      <section className="card" style={{ maxWidth: 560 }}>
        <label className="k" htmlFor="name">Display name</label>
        <input id="name" type="text" value={name} placeholder="Ada Lovelace"
               onChange={(e) => setName(e.target.value)}
               style={{ margin: 'var(--s2) 0 var(--s5)' }} />

        <div className="k" style={{ marginBottom: 'var(--s2)' }}>Default languages</div>
        <div style={{ display: 'flex', gap: 'var(--s4)', marginBottom: 'var(--s5)' }}>
          <div style={{ flex: 1 }}>
            <label className="n" htmlFor="theirs">They speak</label>
            <select id="theirs" value={theirs} onChange={(e) => setTheirs(e.target.value)}
                    style={{ marginTop: 'var(--s1)' }}>
              {LANGS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
            </select>
          </div>
          <div style={{ flex: 1 }}>
            <label className="n" htmlFor="yours">You speak</label>
            <select id="yours" value={yours} onChange={(e) => setYours(e.target.value)}
                    style={{ marginTop: 'var(--s1)' }}>
              {LANGS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
            </select>
          </div>
        </div>

        <div className="k" style={{ marginBottom: 'var(--s2)' }}>Theme</div>
        <div style={{ display: 'flex', gap: 'var(--s2)', marginBottom: 'var(--s6)' }}>
          <button onClick={() => setTheme(false)}
                  className={!dark ? 'primary' : undefined} style={dark ? ghost : undefined}>Light</button>
          <button onClick={() => setTheme(true)}
                  className={dark ? 'primary' : undefined} style={dark ? undefined : ghost}>Dark</button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--s4)' }}>
          <button className="primary" onClick={save}>Save</button>
          {saved && <span className="note">Saved in this browser.</span>}
        </div>
      </section>

      <p className="note" style={{ marginTop: 'var(--s5)', maxWidth: '62ch' }}>
        These are kept in this browser. There is no profile on our side yet, so
        they will not follow you to another computer.
      </p>

      <div className="table-head"><h2>Transcripts</h2></div>
      <p className="note" style={{ maxWidth: '62ch' }}>
        Transcripts are not stored, and there is deliberately no switch here to
        turn them on. Keeping them would mean putting what was said into our
        database, and that decision has not been taken. Today a call leaves
        behind only its date, languages and length — see{' '}
        <Link href="/history">History</Link>.
      </p>

      <div className="table-head"><h2>Account</h2></div>
      <p className="note" style={{ marginBottom: 'var(--s4)' }}>Signed in as {email}.</p>
      <button onClick={signOut} style={ghost}>Sign out</button>
    </>
  );
}
