'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import {
  LayoutGrid, BarChart3, ScrollText, CreditCard, Download, Settings, User,
  ChevronLeft, ChevronRight, Sun, Moon,
} from 'lucide-react';
import { supabaseBrowser } from '../../lib/supabase-browser';

// The seven routes PRD §10 specifies, in its order.
const LINKS = [
  { href: '/dashboard', label: 'Dashboard', Icon: LayoutGrid },
  { href: '/usage',     label: 'Usage',     Icon: BarChart3 },
  { href: '/history',   label: 'History',   Icon: ScrollText },
  { href: '/billing',   label: 'Billing',   Icon: CreditCard },
  { href: '/download',  label: 'Download',  Icon: Download },
  { href: '/settings',  label: 'Settings',  Icon: Settings },
  { href: '/profile',   label: 'Profile',   Icon: User },
];

/** Two letters from an email: "ada.lovelace@x.com" -> "AL", "bob@x.com" -> "BO". */
function initials(email) {
  if (!email) return '··';
  const local = email.split('@')[0];
  const parts = local.split(/[._-]+/).filter(Boolean);
  const two = parts.length > 1
    ? parts[0][0] + parts[1][0]
    : local.slice(0, 2);
  return two.toUpperCase();
}

export default function Rail() {
  const path = usePathname();
  const [email, setEmail] = useState(null);
  const [ready, setReady] = useState(false);
  const [dark, setDark] = useState(false);
  // Starts expanded and is corrected on mount. Reading localStorage during
  // render would not match the server-rendered HTML and React would throw it
  // away; one frame of the default is cheaper than a hydration mismatch.
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    try {
      setDark(localStorage.getItem('web-theme') === 'dark');
      setCollapsed(localStorage.getItem('web-rail') === 'collapsed');
    } catch {}
    const sb = supabaseBrowser();
    sb.auth.getUser()
      .then(({ data }) => { setEmail(data?.user?.email || null); setReady(true); })
      .catch(() => setReady(true));
    const { data: sub } = sb.auth.onAuthStateChange((_e, s) => setEmail(s?.user?.email || null));
    return () => sub?.subscription?.unsubscribe();
  }, []);

  function toggleTheme() {
    const next = !dark;
    setDark(next);
    if (next) document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    try { localStorage.setItem('web-theme', next ? 'dark' : 'light'); } catch {}
  }

  function toggleRail() {
    const next = !collapsed;
    setCollapsed(next);
    try { localStorage.setItem('web-rail', next ? 'collapsed' : 'expanded'); } catch {}
  }

  return (
    <aside className={`rail${collapsed ? ' collapsed' : ''}`}>
      <div className="rail-top">
        <Link className="mark" href="/dashboard" title="AI Interpreter">
          <span className="dot" />
          <span className="word">AI Interpreter</span>
        </Link>
        <button className="railtoggle" onClick={toggleRail}
                title={collapsed ? 'Expand the sidebar' : 'Collapse the sidebar'}
                aria-label={collapsed ? 'Expand the sidebar' : 'Collapse the sidebar'}>
          {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </div>

      <nav>
        {LINKS.map(({ href, label, Icon }) => (
          <Link key={href} href={href} className={path === href ? 'on' : ''}
                title={collapsed ? label : undefined}>
            <Icon size={18} strokeWidth={1.8} />
            <span className="word">{label}</span>
          </Link>
        ))}
      </nav>

      <div className="foot">
        <button className="themebtn" onClick={toggleTheme}
                title={dark ? 'Switch to the light theme' : 'Switch to the dark theme'}
                aria-label={dark ? 'Switch to the light theme' : 'Switch to the dark theme'}>
          {dark ? <Sun size={18} strokeWidth={1.8} /> : <Moon size={18} strokeWidth={1.8} />}
          <span className="word">{dark ? 'Light theme' : 'Dark theme'}</span>
        </button>

        {ready && (email ? (
          <div className="acct" title={email}>
            <span className="avatar">{initials(email)}</span>
            <span className="word who">{email}</span>
          </div>
        ) : (
          <Link className="acct" href="/login" title="Sign in">
            <span className="avatar">··</span>
            <span className="word who">Sign in</span>
          </Link>
        ))}
      </div>
    </aside>
  );
}
