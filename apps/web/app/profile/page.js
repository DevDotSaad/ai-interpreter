'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { supabaseBrowser } from '../../lib/supabase-browser';

/**
 * PRD §10: "/profile - user/account management."
 *
 * Deletion is a mailto, not a button. A button implies something happens on
 * the other side of it, and there is no endpoint, no queue and nobody watching
 * one yet. An address a person actually reads is the honest version of the
 * same promise, and it can become a button the day it is real.
 */
export default function Profile() {
  const [user, setUser] = useState(undefined);

  useEffect(() => {
    supabaseBrowser().auth.getUser()
      .then(({ data }) => setUser(data?.user || null))
      .catch(() => setUser(null));
  }, []);

  if (user === undefined) return <p className="note">Loading…</p>;
  if (!user) {
    return (
      <div className="page-head">
        <h1>Profile</h1>
        <p className="sub"><Link href="/login">Sign in</Link> to see your account.</p>
      </div>
    );
  }

  const since = user.created_at
    ? new Date(user.created_at).toLocaleDateString(undefined,
        { day: 'numeric', month: 'long', year: 'numeric' })
    : '—';
  const subject = encodeURIComponent('Account deletion request');
  const body = encodeURIComponent(
    'Please delete the account for ' + user.email + '.\n\nAccount id: ' + user.id + '\n');

  return (
    <>
      <div className="page-head">
        <h1>Profile</h1>
        <p className="sub">Your account.</p>
      </div>

      <table style={{ maxWidth: 640 }}>
        <tbody>
          <tr>
            <td style={{ width: '34%', color: 'var(--muted)' }}>Email</td>
            <td>{user.email}</td>
          </tr>
          <tr>
            <td style={{ color: 'var(--muted)' }}>Member since</td>
            <td className="tnum">{since}</td>
          </tr>
          <tr>
            <td style={{ color: 'var(--muted)' }}>Account id</td>
            <td className="tnum note">{user.id}</td>
          </tr>
        </tbody>
      </table>

      <div className="table-head"><h2>Deleting your account</h2></div>
      <p className="note" style={{ maxWidth: '62ch' }}>
        Ask and it is done, along with every usage record attached to it. There
        are no transcripts to delete, because none were ever stored.{' '}
        <a href={'mailto:privacy@example.com?subject=' + subject + '&body=' + body}>
          Request account deletion
        </a>.
      </p>
    </>
  );
}
