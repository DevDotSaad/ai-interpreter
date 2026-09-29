'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Home from './components/marketing/Home';
import { supabaseBrowser } from '../lib/supabase-browser';

/**
 * Visitors get the marketing home; a signed-in user goes to their dashboard.
 *
 * Nothing is rendered until the session is known. Showing the marketing page
 * first and redirecting after would flash a sales pitch at a paying customer
 * every time they open the app, and rendering the dashboard first would flash
 * an empty app at someone who has never signed in.
 */
export default function Page() {
  const router = useRouter();
  const [state, setState] = useState('unknown');

  useEffect(() => {
    let alive = true;
    const sb = supabaseBrowser();
    if (!sb) { setState('visitor'); return; }
    sb.auth.getSession()
      .then(({ data }) => {
        if (!alive) return;
        if (data?.session) { setState('member'); router.replace('/dashboard'); }
        else setState('visitor');
      })
      .catch(() => { if (alive) setState('visitor'); });
    return () => { alive = false; };
  }, [router]);

  if (state !== 'visitor') return <div style={{ minHeight: '100vh' }} aria-busy="true" />;
  return <Home />;
}
