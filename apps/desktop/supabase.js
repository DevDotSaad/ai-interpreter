// Auth against Supabase's REST endpoints, with no client library.
//
// Deliberately dependency-free: @supabase/supabase-js exists to manage sessions
// in a browser, and this is a main process that already has fetch and a place to
// put a file. Fewer moving parts in the thing that holds the only credential.
//
// The anon key is not a secret - it is designed to ship in clients, and every
// rule that matters is a row-level security policy on the server (ADR 0004).
// The refresh token IS a secret, so it goes through Electron's safeStorage,
// which is backed by DPAPI on Windows and the keychain on macOS.

const fs = require('fs');
const path = require('path');

// Long enough for a slow connection, short enough that the sign-in gate
// always appears rather than leaving a blank window.
const AUTH_TIMEOUT_MS = 12000;

let cfg = null;
let live = null;   // in-memory access token; see validToken

/** URL and anon key from the environment, or the repo's .env. */
function config(repoRoot) {
  if (cfg) return cfg;
  let url = process.env.SUPABASE_URL;
  let key = process.env.SUPABASE_ANON_KEY;
  const envFile = path.join(repoRoot, '.env');
  if ((!url || !key) && fs.existsSync(envFile)) {
    for (const raw of fs.readFileSync(envFile, 'utf8').split(/\r?\n/)) {
      const line = raw.trim();
      if (!line || line.startsWith('#') || !line.includes('=')) continue;
      const i = line.indexOf('=');
      const k = line.slice(0, i).trim();
      const v = line.slice(i + 1).trim().replace(/^["']|["']$/g, '');
      if (k === 'SUPABASE_URL' && !url) url = v;
      if (k === 'SUPABASE_ANON_KEY' && !key) key = v;
    }
  }
  cfg = { url: (url || '').replace(/\/$/, ''), key: key || '' };
  return cfg;
}

function sessionFile(app) {
  return path.join(app.getPath('userData'), 'session.bin');
}

function saveSession(app, safeStorage, session) {
  live = session || null;        // or sign-out leaves a usable token in memory
  const file = sessionFile(app);
  try {
    if (!session) {
      if (fs.existsSync(file)) fs.unlinkSync(file);
      return;
    }
    const json = JSON.stringify(session);
    const payload = safeStorage && safeStorage.isEncryptionAvailable()
      ? safeStorage.encryptString(json)
      : // Better to store it and say so than to make the user sign in every
        // launch; the file sits in the per-user app data directory.
        Buffer.from(JSON.stringify({ plaintext: json }), 'utf8');
    // Write then rename, never write in place. writeFileSync truncates first,
    // so a reader arriving mid-write sees a partial file - which read as "no
    // session" and put a sign-in form in front of someone who was signed in.
    const tmp = `${file}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, payload, { mode: 0o600 });
    fs.renameSync(tmp, file);           // atomic within the directory
  } catch (e) { /* a failed save costs a re-login, nothing more */ }
}

/**
 * Read the stored session, distinguishing THREE outcomes.
 *
 * "There is no session" and "I could not read the session" are different
 * facts and must not collapse into one: the first means show a sign-in form,
 * the second means try again. Returning null for both is what put a login
 * screen in front of a signed-in user when a read landed mid-write.
 *
 * @returns {{state: 'none'|'ok'|'unreadable', session: object|null}}
 */
function readSession(app, safeStorage) {
  const file = sessionFile(app);
  try {
    if (!fs.existsSync(file)) return { state: 'none', session: null };
    const buf = fs.readFileSync(file);
    if (safeStorage && safeStorage.isEncryptionAvailable()) {
      try {
        return { state: 'ok', session: JSON.parse(safeStorage.decryptString(buf)) };
      } catch (e) { /* not encrypted with this key, or truncated - try plain */ }
    }
    const parsed = JSON.parse(buf.toString('utf8'));
    if (parsed && parsed.plaintext) {
      return { state: 'ok', session: JSON.parse(parsed.plaintext) };
    }
    return { state: 'unreadable', session: null };
  } catch (e) {
    // The file is there and we cannot make sense of it. Being unable to read
    // it is not evidence that nobody is signed in.
    return { state: 'unreadable', session: null };
  }
}

function loadSession(app, safeStorage) {
  return readSession(app, safeStorage).session;
}

async function call(repoRoot, endpoint, body, token) {
  const { url, key } = config(repoRoot);
  if (!url || !key) {
    return { ok: false, error: 'Supabase is not configured: SUPABASE_URL and ' +
                              'SUPABASE_ANON_KEY are missing from .env' };
  }
  try {
    // A timeout, because fetch has none. Without it an auth server that
    // accepts the connection and then says nothing hangs this call forever —
    // and since the launch gate waits on it, the window would sit blank rather
    // than showing a sign-in form or an offline message.
    const res = await fetch(`${url}/auth/v1/${endpoint}`, {
      method: 'POST',
      signal: AbortSignal.timeout(AUTH_TIMEOUT_MS),
      headers: {
        apikey: key,
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body || {}),
    });
    const text = await res.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch (e) { data = { raw: text }; }
    if (!res.ok) {
      return { ok: false, error: data.error_description || data.msg ||
                                 data.error || `HTTP ${res.status}` };
    }
    return { ok: true, data };
  } catch (e) {
    // The auth server was not reached at all. Kept distinct from a rejection,
    // because the two must lead to opposite outcomes: a refused token means
    // sign in again, an unreachable server means try later with the token we
    // already have. Conflating them signs people out over hotel wifi.
    return { ok: false, network: true, error: `${e.name}: ${e.message}` };
  }
}

function expiresAt(data) {
  return Date.now() + ((data.expires_in || 3600) - 60) * 1000;   // refresh a minute early
}

async function signIn(repoRoot, email, password) {
  const r = await call(repoRoot, 'token?grant_type=password', { email, password });
  if (!r.ok) return r;
  return { ok: true, session: {
    access_token: r.data.access_token, refresh_token: r.data.refresh_token,
    expires_at: expiresAt(r.data), email: r.data.user?.email,
    user_id: r.data.user?.id } };
}

async function signUp(repoRoot, email, password) {
  const r = await call(repoRoot, 'signup', { email, password });
  if (!r.ok) return r;
  // This project has mailer_autoconfirm off, so a new account has no session
  // until the confirmation link is clicked. Say so rather than appearing to
  // succeed and then failing to sync.
  if (!r.data.access_token) {
    return { ok: true, needsConfirmation: true, email };
  }
  return { ok: true, session: {
    access_token: r.data.access_token, refresh_token: r.data.refresh_token,
    expires_at: expiresAt(r.data), email: r.data.user?.email,
    user_id: r.data.user?.id } };
}

async function refresh(repoRoot, session) {
  if (!session?.refresh_token) return { ok: false, error: 'no refresh token' };
  const r = await call(repoRoot, 'token?grant_type=refresh_token',
                       { refresh_token: session.refresh_token });
  if (!r.ok) return { ...r, network: r.network === true };
  return { ok: true, session: {
    access_token: r.data.access_token, refresh_token: r.data.refresh_token,
    expires_at: expiresAt(r.data), email: r.data.user?.email || session.email,
    user_id: r.data.user?.id || session.user_id } };
}

// `live` is declared at the top: the access token lives in memory, not on disk.
// It is good for about an hour, and writing a short-lived secret to disk on
// every refresh would put it there far more often than the long-lived refresh
// token needs to be.

// ONE refresh at a time, shared by every caller.
//
// Supabase ROTATES the refresh token on every use: the old one is invalidated
// the moment a new pair is issued. Two concurrent refreshes therefore race, the
// loser is told its token is already spent, and treating that as "signed out"
// deletes a session that was perfectly good. That is not theoretical - it
// signed a real user out during testing, from nothing more than two calls to
// authStatus() landing at the same moment.
let inFlight = null;

/** A token good for right now, refreshing first if it is about to expire.
 *
 *  Only a REJECTION of a refresh we actually performed clears the stored
 *  session. A network failure returns `offline` and leaves it alone: someone
 *  whose only problem is a dropped connection should not be asked for a
 *  password they may not have to hand, and throwing the refresh token away
 *  would make that the permanent state.
 */
async function validToken(repoRoot, app, safeStorage) {
  if (live && Date.now() < live.expires_at) return { ok: true, session: live };

  const { state, session } = readSession(app, safeStorage);
  if (state === 'none') return { ok: false, error: 'not signed in' };
  if (state === 'unreadable') {
    // Transient: almost always a read that raced a write. Never delete the
    // file here, and never tell the caller they are signed out.
    return { ok: false, unknown: true, error: 'could not read the stored session' };
  }
  if (Date.now() < (session.expires_at || 0)) {
    live = session;
    return { ok: true, session };
  }

  if (!inFlight) {
    inFlight = (async () => {
      const r = await refresh(repoRoot, session);
      if (r.ok) {
        live = r.session;
        saveSession(app, safeStorage, r.session);
        return { ok: true, session: r.session };
      }
      if (r.network) return { ok: false, offline: true, error: r.error, session };
      live = null;
      saveSession(app, safeStorage, null);
      return r;
    })().finally(() => { inFlight = null; });
  }
  return inFlight;
}

module.exports = { config, signIn, signUp, refresh, validToken,
                   saveSession, loadSession, readSession };
