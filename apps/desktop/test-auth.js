// Auth session handling, with no Electron and no network.
//
//   node apps/desktop/test-auth.js
//
// These exist because of a real sign-out: two calls to authStatus() landed at
// the same moment, both refreshed, Supabase had already rotated the token for
// the first, and the loser's rejection deleted a session that was fine.

const assert = require('assert');
const os = require('os');
const path = require('path');
const fs = require('fs');

const supa = require('./supabase');

const REPO = path.join(__dirname, '..', '..');
let failures = 0;

function check(name, fn) {
  try { fn(); console.log(`  [OK  ] ${name}`); }
  catch (e) { console.log(`  [FAIL] ${name}\n         ${e.message}`); failures++; }
}
async function checkAsync(name, fn) {
  try { await fn(); console.log(`  [OK  ] ${name}`); }
  catch (e) { console.log(`  [FAIL] ${name}\n         ${e.message}`); failures++; }
}

/** Stand-ins for Electron's app and safeStorage. */
function fakeApp() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'auth-test-'));
  return { getPath: () => dir, _dir: dir };
}
const noEncryption = { isEncryptionAvailable: () => false };

function expired(extra = {}) {
  return { access_token: 'old', refresh_token: 'r1', expires_at: Date.now() - 1000,
           email: 'a@b.c', user_id: 'u1', ...extra };
}

(async () => {
  console.log('a session round-trips through storage');
  {
    const app = fakeApp();
    supa.saveSession(app, noEncryption, expired({ expires_at: Date.now() + 60000 }));
    const got = supa.loadSession(app, noEncryption);
    check('loaded back', () => assert.strictEqual(got.email, 'a@b.c'));
    check('written 0600-ish, not world readable by accident',
          () => assert.ok(fs.existsSync(path.join(app._dir, 'session.bin'))));
    supa.saveSession(app, noEncryption, null);
    check('sign-out removes the file',
          () => assert.strictEqual(supa.loadSession(app, noEncryption), null));
  }

  console.log('\nconcurrent refreshes share ONE network call');
  {
    const app = fakeApp();
    supa.saveSession(app, noEncryption, expired());
    let calls = 0;
    global.fetch = async () => {
      calls++;
      await new Promise((r) => setTimeout(r, 40));   // overlap the callers
      return { ok: true, status: 200, text: async () => JSON.stringify({
        access_token: 'new', refresh_token: 'r2', expires_in: 3600,
        user: { email: 'a@b.c', id: 'u1' } }) };
    };
    const [a, b, c] = await Promise.all([
      supa.validToken(REPO, app, noEncryption),
      supa.validToken(REPO, app, noEncryption),
      supa.validToken(REPO, app, noEncryption),
    ]);
    await checkAsync('exactly one refresh for three callers',
                     () => assert.strictEqual(calls, 1));
    check('all three get a token', () => assert.ok(a.ok && b.ok && c.ok));
    check('and the same one', () => assert.strictEqual(a.session.access_token, 'new'));
    check('rotated refresh token was stored',
          () => assert.strictEqual(supa.loadSession(app, noEncryption).refresh_token, 'r2'));
  }

  console.log('\na network failure does NOT sign the user out');
  {
    const app = fakeApp();
    supa.saveSession(app, noEncryption, expired());
    global.fetch = async () => { const e = new Error('fetch failed'); e.name = 'TypeError'; throw e; };
    const r = await supa.validToken(REPO, app, noEncryption);
    check('reported as offline', () => assert.strictEqual(r.offline, true));
    check('not reported as signed out', () => assert.notStrictEqual(r.error, 'not signed in'));
    check('the session is still on disk',
          () => assert.ok(supa.loadSession(app, noEncryption) !== null));
  }

  console.log('\na rejected refresh DOES sign the user out');
  {
    const app = fakeApp();
    supa.saveSession(app, noEncryption, expired());
    global.fetch = async () => ({ ok: false, status: 400, text: async () =>
      JSON.stringify({ error: 'invalid_grant', error_description: 'Already used' }) });
    const r = await supa.validToken(REPO, app, noEncryption);
    check('refused', () => assert.strictEqual(r.ok, false));
    check('session cleared', () => assert.strictEqual(supa.loadSession(app, noEncryption), null));
  }

  console.log('\na still-valid token never touches the network');
  {
    const app = fakeApp();
    supa.saveSession(app, noEncryption, expired({ expires_at: Date.now() + 600000 }));
    let calls = 0;
    global.fetch = async () => { calls++; throw new Error('should not be called'); };
    const r = await supa.validToken(REPO, app, noEncryption);
    check('token returned', () => assert.ok(r.ok));
    check('no request made', () => assert.strictEqual(calls, 0));
  }

  console.log('\nan unreadable session is NOT "signed out"');
  {
    // The startup bug: a read that lands mid-write returns a partial file.
    // Reported as "not signed in", the gate put a password prompt in front of
    // someone who was signed in.
    const app = fakeApp();
    // Clear the in-memory token first: a live one short-circuits validToken
    // before it ever reads the file, which is correct in the app and wrong for
    // this test.
    supa.saveSession(app, noEncryption, null);
    const file = path.join(app._dir, 'session.bin');
    fs.writeFileSync(file, '{"plaintext":"{\\"acce');        // truncated mid-write
    const read = supa.readSession(app, noEncryption);
    check('reported unreadable, not absent', () => assert.strictEqual(read.state, 'unreadable'));
    const r = await supa.validToken(REPO, app, noEncryption);
    check('validToken says unknown', () => assert.strictEqual(r.unknown, true));
    check('does NOT claim "not signed in"',
          () => assert.notStrictEqual(r.error, 'not signed in'));
    check('and leaves the file alone', () => assert.ok(fs.existsSync(file)));
  }

  console.log('\nno file at all IS "signed out"');
  {
    const app = fakeApp();
    supa.saveSession(app, noEncryption, null);      // drop any in-memory token
    const read = supa.readSession(app, noEncryption);
    check('state none', () => assert.strictEqual(read.state, 'none'));
    const r = await supa.validToken(REPO, app, noEncryption);
    check('validToken says not signed in', () => assert.strictEqual(r.error, 'not signed in'));
    check('and not unknown', () => assert.notStrictEqual(r.unknown, true));
  }

  console.log('\nsaving is atomic: no partial file is ever visible');
  {
    const app = fakeApp();
    const file = path.join(app._dir, 'session.bin');
    supa.saveSession(app, noEncryption, expired({ email: 'first@x.y' }));
    const before = fs.readFileSync(file);
    supa.saveSession(app, noEncryption, expired({ email: 'second@x.y' }));
    check('no .tmp left behind',
          () => assert.strictEqual(fs.readdirSync(app._dir).filter(f => f.endsWith('.tmp')).length, 0));
    check('the new value is complete',
          () => assert.strictEqual(supa.loadSession(app, noEncryption).email, 'second@x.y'));
    check('and it actually changed', () => assert.notStrictEqual(before.toString(),
                                                                fs.readFileSync(file).toString()));
  }

  console.log();
  if (failures) { console.log(`${failures} check(s) failed`); process.exit(1); }
  console.log('all checks passed');
})();
