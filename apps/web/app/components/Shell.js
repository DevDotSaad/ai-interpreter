'use client';

import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import Rail from './Rail';
import { supabaseBrowser } from '../../lib/supabase-browser';

/* Which chrome a page gets.
 *
 * Route groups would be the tidy way to do this, except that /download and
 * /login have to answer on ONE path for both audiences - a visitor downloading
 * the installer and a signed-in user doing the same thing - and two route
 * groups cannot serve the same URL. So the decision is made here instead, from
 * the path and the session.
 */
const APP_ROUTES = ['/dashboard', '/usage', '/history', '/billing', '/settings', '/profile'];

/** Pages that belong to whoever is looking at them. */
const EITHER = ['/download', '/login'];

export default function Shell({ children }) {
  const path = usePathname() || '/';
  const isApp = APP_ROUTES.some((r) => path === r || path.startsWith(r + '/'));
  const isEither = EITHER.some((r) => path === r || path.startsWith(r + '/'));

  // Nothing is rendered until the session is known, which is the whole point:
  // a visitor must never see the app's rail flash before being redirected, and
  // a signed-in user must never see the marketing home. Guessing either way
  // shows the wrong product for a frame.
  const [signedIn, setSignedIn] = useState(null);

  useEffect(() => {
    let alive = true;
    const sb = supabaseBrowser();
    if (!sb) { setSignedIn(false); return; }        // unconfigured: treat as a visitor
    sb.auth.getSession()
      .then(({ data }) => { if (alive) setSignedIn(!!data?.session); })
      .catch(() => { if (alive) setSignedIn(false); });
    const { data: sub } = sb.auth.onAuthStateChange((_e, s) => {
      if (alive) setSignedIn(!!s);
    });
    return () => { alive = false; sub?.subscription?.unsubscribe?.(); };
  }, []);

  if (isApp) {
    // App routes authenticate themselves; the rail is theirs unconditionally.
    return (
      <div className="shell">
        <Rail />
        <div className="content"><main className="wrap">{children}</main></div>
      </div>
    );
  }

  if (signedIn === null) {
    // Deliberately empty. A spinner here would flash on every navigation for
    // the few milliseconds a cached session takes to resolve.
    return <div style={{ minHeight: '100vh' }} aria-busy="true" />;
  }

  if (isEither && signedIn) {
    return (
      <div className="shell">
        <Rail />
        <div className="content"><main className="wrap">{children}</main></div>
      </div>
    );
  }

  return children;
}
