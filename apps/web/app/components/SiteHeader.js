'use client';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import NavLinks from './NavLinks';
import { supabaseBrowser } from '../../lib/supabase-browser';

export default function SiteHeader() {
  const [email, setEmail] = useState(null);
  const [ready, setReady] = useState(false);
  const [theme, setTheme] = useState('dark');

  useEffect(() => {
    try { setTheme(localStorage.getItem('theme') === 'light' ? 'light' : 'dark'); } catch {}
    const sb = supabaseBrowser();
    sb.auth.getUser().then(({ data }) => { setEmail(data?.user?.email || null); setReady(true); })
      .catch(() => setReady(true));
    const { data: sub } = sb.auth.onAuthStateChange((_e, session) => {
      setEmail(session?.user?.email || null);
    });
    return () => sub?.subscription?.unsubscribe();
  }, []);

  function toggleTheme() {
    const next = theme === 'light' ? 'dark' : 'light';
    setTheme(next);
    document.documentElement.setAttribute('data-theme', next === 'light' ? 'light' : '');
    if (next === 'dark') document.documentElement.removeAttribute('data-theme');
    try { localStorage.setItem('theme', next); } catch {}
  }

  return (
    <header className="topbar">
      <Link className="brand" href="/dashboard"><span className="dot" />AI <b>Interpreter</b></Link>
      <NavLinks />
      <span className="spacer" />
      <button onClick={toggleTheme} title={theme === 'light' ? 'Switch to dark' : 'Switch to light'}
              style={{ padding: '4px 10px' }}>{theme === 'light' ? '\u25D1' : '\u25D0'}</button>
      {ready && (email
        ? <span className="note" title={email}>{email}</span>
        : <Link href="/login">Sign in</Link>)}
    </header>
  );
}
