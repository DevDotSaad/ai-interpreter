'use client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import { supabaseBrowser } from '../../lib/supabase-browser';

// The seven routes PRD §10 specifies, in its order.
const LINKS = [
  { href: '/dashboard', label: 'Dashboard' },
  { href: '/usage', label: 'Usage' },
  { href: '/history', label: 'History' },
  { href: '/billing', label: 'Billing' },
  { href: '/download', label: 'Download' },
  { href: '/settings', label: 'Settings' },
  { href: '/profile', label: 'Profile' },
];

export default function Rail() {
  const path = usePathname();
  const [email, setEmail] = useState(null);
  const [ready, setReady] = useState(false);
  const [dark, setDark] = useState(false);

  useEffect(() => {
    try { setDark(localStorage.getItem('web-theme') === 'dark'); } catch {}
    const sb = supabaseBrowser();
    sb.auth.getUser()
      .then(({ data }) => { setEmail(data?.user?.email || null); setReady(true); })
      .catch(() => setReady(true));
    const { data: sub } = sb.auth.onAuthStateChange((_e, s) => setEmail(s?.user?.email || null));
    return () => sub?.subscription?.unsubscribe();
  }, []);

  function toggle() {
    const next = !dark;
    setDark(next);
    // Kept under its own key: the desktop overlay defaults to dark and the web
    // to light, and one machine should not have to agree with itself.
    if (next) document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    try { localStorage.setItem('web-theme', next ? 'dark' : 'light'); } catch {}
  }

  return (
    <aside className="rail">
      <Link className="mark" href="/dashboard"><span className="dot" />AI Interpreter</Link>
      <nav>
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href} className={path === l.href ? 'on' : ''}>{l.label}</Link>
        ))}
      </nav>
      <div className="foot">
        {ready && (email
          ? <div className="who" title={email}>{email}</div>
          : <Link className="who" href="/login">Sign in</Link>)}
        <button onClick={toggle}>{dark ? 'Light theme' : 'Dark theme'}</button>
      </div>
    </aside>
  );
}
