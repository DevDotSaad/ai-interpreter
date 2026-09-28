const { app, BrowserWindow, ipcMain, safeStorage, screen, shell } = require('electron');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const readline = require('readline');
const supa = require('./supabase');

// Repo layout: apps/desktop -> repo root
const REPO = path.resolve(__dirname, '..', '..');
const WORKER = path.join(REPO, 'services', 'local-worker', 'run_worker.py');

// Where the worker's Python might live. A fresh clone creates .venv at the
// repo root; this machine's original environment lives under phase0/. Checked
// in order, and INTERPRETER_PYTHON overrides everything.
const PYTHON_CANDIDATES = [
  process.env.INTERPRETER_PYTHON,
  path.join(REPO, '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'phase0', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, '.venv', 'bin', 'python'),
].filter(Boolean);

function findPython() {
  return PYTHON_CANDIDATES.find((p) => fs.existsSync(p)) || null;
}

// One copy at a time. Two overlays would both read-modify-write the same
// session file, and Supabase rotates the refresh token on every use - whichever
// writes second stores a token the other has already invalidated, signing the
// user out with no explanation. They would also both hold the same audio
// devices and meter the same conversation twice.
if (!app.requestSingleInstanceLock()) {
  app.exit(0);                 // exit, not quit: quit() would run before-quit
} else {
  app.on('second-instance', () => {
    if (!win) return;
    if (win.isMinimized()) win.restore();
    win.show();
    win.focus();
  });
}

let win = null;
let worker = null;

function createWindow() {
  win = new BrowserWindow({
    width: 460, height: 620,
    frame: false, transparent: true, resizable: true,
    alwaysOnTop: true, skipTaskbar: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true, nodeIntegration: false,
    },
  });
  // Carried over from SalesCoach - each of these earns its place for an
  // overlay that sits on top of a call:
  win.setContentProtection(true);                       // hidden from screen shares
  win.setAlwaysOnTop(true, 'screen-saver');             // stays above full-screen calls
  try { win.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true }); } catch (e) {}
  const { width } = screen.getPrimaryDisplay().workAreaSize;
  win.setPosition(width - 480, 40);
  // --demo puts the window in fixture mode: sample captions, no worker. It
  // exists for screenshots and is the ONLY path that shows invented text.
  win.loadFile(path.join(__dirname, 'index.html'),
               process.argv.includes('--demo') ? { search: 'demo=1' } : undefined);
}

function send(channel, payload) {
  if (win && !win.isDestroyed()) win.webContents.send(channel, payload);
}

function startWorker(options = {}) {
  if (worker) return { ok: true, already: true };
  const PYTHON = findPython();
  if (!PYTHON) {
    return { ok: false, error:
      `No Python environment found. Looked in:\n  ${PYTHON_CANDIDATES.join('\n  ')}\n` +
      'Create one (see services/local-worker/README.md) or set INTERPRETER_PYTHON.' };
  }
  if (!fs.existsSync(WORKER)) return { ok: false, error: `Worker not found at ${WORKER}` };

  const args = [WORKER, '--from', options.from || 'fr', '--to', options.to || 'en',
                '--direction', options.direction || 'incoming'];
  if (options.outFrom) args.push('--out-from', options.outFrom);
  if (options.outTo) args.push('--out-to', options.outTo);
  if (options.monitor) args.push('--monitor');
  if (options.headphones) args.push('--headphones');
  if (options.noSpeak) args.push('--no-speak');
  if (options.noMic) args.push('--no-mic');
  if (options.glossary) args.push('--glossary', options.glossary);
  if (options.demo) args.push('--demo', options.demo);

  // PYTHONIOENCODING belts-and-braces the worker's own reconfigure(): both
  // sides of this pipe must agree on UTF-8, or accented characters arrive as
  // U+FFFD in the captions.
  const env = { ...process.env, PYTHONIOENCODING: 'utf-8' };
  const proc = spawn(PYTHON, args, { cwd: REPO, windowsHide: true, env });
  worker = proc;

  // One JSON event per line on stdout - no polling, and partial lines are
  // handled by readline rather than by guessing at chunk boundaries.
  readline.createInterface({ input: proc.stdout }).on('line', (line) => {
    const text = line.trim();
    if (!text.startsWith('{')) return;
    try {
      send('worker-event', JSON.parse(text));
    } catch (e) {
      send('worker-event', { type: 'error', component: 'ipc', message: `bad JSON: ${text.slice(0, 120)}` });
    }
  });

  // stderr is logs, not events: surface it without trying to parse it.
  readline.createInterface({ input: proc.stderr }).on('line', (line) => {
    if (line.trim()) send('worker-log', line);
  });

  // Only the CURRENT worker may report that it exited. A late exit from one we
  // have already replaced would otherwise tell the UI it had stopped while a
  // new worker was starting - which desynchronises the Start/Stop button and
  // makes the next click spawn a second worker instead of stopping the first.
  proc.on('exit', (code) => {
    if (worker !== proc) return;
    worker = null;
    send('worker-event', { type: 'status', state: 'exited', code });
  });

  return { ok: true };
}

function stopWorker() {
  if (!worker) return { ok: true };
  // Kill the TREE, not the process we spawned. A venv's python.exe on Windows
  // is a launcher that runs the real interpreter as a child: killing only the
  // launcher fires our exit handler, tells the UI it stopped, and leaves the
  // actual worker alive still holding the WASAPI loopback. Every Start/Stop
  // then orphaned one, and the next run captured nothing.
  if (process.platform === 'win32') {
    try {
      spawn('taskkill', ['/pid', String(worker.pid), '/T', '/F'], { windowsHide: true });
    } catch (e) {
      try { worker.kill(); } catch (e2) {}
    }
  } else {
    try { worker.kill(); } catch (e) {}
  }
  // `worker` is cleared by the exit handler above, which is also what tells
  // the UI we have stopped: the Python side gets no chance to emit its own
  // "stopped" event when it is killed.
  return { ok: true };
}

app.whenReady().then(createWindow);
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
app.on('before-quit', stopWorker);

/** Ask the worker what this machine offers, so the UI can show the real
 *  loopback device and the real per-pair status instead of a hard-coded list.
 *  Runs to completion and exits; this is not the long-lived worker. */
function probeDevices() {
  return new Promise((resolve) => {
    const PYTHON = findPython();
    if (!PYTHON) return resolve({ ok: false, error: 'No Python environment found.' });
    const p = spawn(PYTHON, [WORKER, '--devices'],
                    { cwd: REPO, windowsHide: true,
                      env: { ...process.env, PYTHONIOENCODING: 'utf-8' } });
    const events = [];
    readline.createInterface({ input: p.stdout }).on('line', (line) => {
      const text = line.trim();
      if (!text.startsWith('{')) return;
      try { events.push(JSON.parse(text)); } catch (e) {}
    });
    p.on('error', (e) => resolve({ ok: false, error: e.message }));
    p.on('exit', () => resolve({ ok: true, events }));
  });
}

/** Usage sync runs in Python, next to the records, and is the only part of the
 *  stack that talks to the network. The token goes through the environment, not
 *  argv, so it stays out of process listings. */
function syncUsage(token) {
  return new Promise((resolve) => {
    const PYTHON = findPython();
    if (!PYTHON) return resolve({ ok: false, error: 'No Python environment found.' });
    const script = path.join(REPO, 'services', 'local-worker', 'sync_usage.py');
    const p = spawn(PYTHON, [script, ...(token ? [] : ['--dry-run'])], {
      cwd: REPO, windowsHide: true,
      env: { ...process.env, PYTHONIOENCODING: 'utf-8',
             ...(token ? { SUPABASE_ACCESS_TOKEN: token } : {}) },
    });
    const events = [];
    readline.createInterface({ input: p.stdout }).on('line', (line) => {
      const t = line.trim();
      if (!t.startsWith('{')) return;
      try { events.push(JSON.parse(t)); } catch (e) {}
    });
    p.on('error', (e) => resolve({ ok: false, error: e.message }));
    p.on('exit', (code) => resolve({ ok: code === 0, code, events }));
  });
}

ipcMain.handle('auth-status', async () => {
  const { url, key } = supa.config(REPO);
  if (!url || !key) {
    return { configured: false, error: 'SUPABASE_URL / SUPABASE_ANON_KEY missing from .env' };
  }
  const r = await supa.validToken(REPO, app, safeStorage);
  const pending = await syncUsage(null);
  const count = (pending.events || []).filter((e) => e.state === 'would_send').length;
  // `offline` is not `signedOut`: there is a stored session, we just could not
  // confirm it. The gate shows a different message for it rather than a form.
  return { configured: true, signedIn: r.ok, offline: r.offline === true,
           unknown: r.unknown === true,
           email: r.ok ? r.session.email : (r.session ? r.session.email : null),
           pending: count };
});

ipcMain.handle('auth-signin', async (_e, { email, password }) => {
  const r = await supa.signIn(REPO, email, password);
  if (r.ok && r.session) supa.saveSession(app, safeStorage, r.session);
  return r;
});

ipcMain.handle('auth-signup', async (_e, { email, password }) => {
  const r = await supa.signUp(REPO, email, password);
  if (r.ok && r.session) supa.saveSession(app, safeStorage, r.session);
  return r;
});

ipcMain.handle('auth-signout', () => {
  supa.saveSession(app, safeStorage, null);
  return { ok: true };
});

ipcMain.handle('usage-sync', async () => {
  const r = await supa.validToken(REPO, app, safeStorage);
  if (!r.ok) return { ok: false, error: 'not signed in' };
  return syncUsage(r.session.access_token);
});

/** Remember where the setup panel sat, so Stop puts it back. */
let idleBounds = null;
let liveMoveHandler = null;

function livePosFile() { return path.join(app.getPath('userData'), 'live-position.json'); }

/** Where the user last dragged the live band, if it is still on a screen. */
function readLivePos(width, height) {
  try {
    const p = JSON.parse(fs.readFileSync(livePosFile(), 'utf8'));
    if (typeof p.x !== 'number' || typeof p.y !== 'number') return null;
    // A monitor that has since been unplugged would otherwise strand the
    // overlay off-screen with no way to get it back.
    const onScreen = screen.getAllDisplays().some((d) => {
      const b = d.workArea;
      return p.x + width > b.x && p.x < b.x + b.width
          && p.y + height > b.y && p.y < b.y + b.height;
    });
    return onScreen ? p : null;
  } catch (e) { return null; }
}

function saveLivePos(bounds) {
  try {
    fs.writeFileSync(livePosFile(), JSON.stringify({ x: bounds.x, y: bounds.y }));
  } catch (e) { /* a lost position costs one drag, nothing more */ }
}

/**
 * LIVE MODE window geometry.
 *
 * Idle is a tall panel in the corner. Live is a wide, short band near the
 * bottom of the screen: a strip of controls and three subtitle cards over
 * whatever call is running behind it. Two columns for full duplex, so "them"
 * and "you" never share a lane.
 */
ipcMain.handle('live-mode', (_e, { live, both }) => {
  if (!win) return { ok: false };
  const area = screen.getPrimaryDisplay().workAreaSize;
  if (live) {
    if (!idleBounds) idleBounds = win.getBounds();
    // The band is a caption band, not a backdrop: subtitles that run the full
    // width of a call are harder to read than ones the eye can take in whole.
    // The window is exactly the band, so everything outside it belongs to the
    // call - nothing to click through because nothing is there.
    const width = Math.min(both ? 760 : 560, area.width - 40);
    const height = 380;
    const saved = readLivePos(width, height);
    win.setBounds({
      x: saved ? saved.x : Math.round((area.width - width) / 2),
      y: saved ? saved.y : area.height - height - 40,
      width, height,
    });
    // The strip is the drag handle; remember wherever it is left.
    if (liveMoveHandler) win.off('moved', liveMoveHandler);
    liveMoveHandler = () => saveLivePos(win.getBounds());
    win.on('moved', liveMoveHandler);
  } else {
    if (liveMoveHandler) { win.off('moved', liveMoveHandler); liveMoveHandler = null; }
    if (idleBounds) win.setBounds(idleBounds);
    idleBounds = null;
    win.setIgnoreMouseEvents(false);
  }
  return { ok: true };
});

/**
 * Click-through everywhere except the strip and the cards.
 *
 * The window covers a band of the screen, but most of that band is empty in
 * live mode - and an invisible rectangle that swallows clicks meant for the
 * call underneath is worse than no overlay at all. The renderer watches the
 * cursor and flips this as it crosses something interactive; `forward: true`
 * is what keeps mousemove arriving while the window is ignoring clicks.
 */
ipcMain.on('click-through', (_e, ignore) => {
  if (win) win.setIgnoreMouseEvents(!!ignore, { forward: true });
});

/** Send one command to the running worker, as a JSON line on its stdin -
 *  the same shape it writes back on stdout. */
ipcMain.handle('worker-command', (_e, cmd) => {
  if (!worker || !worker.stdin || worker.stdin.destroyed) {
    return { ok: false, error: 'the worker is not running' };
  }
  try {
    worker.stdin.write(JSON.stringify(cmd) + '\n');
    return { ok: true };
  } catch (e) {
    return { ok: false, error: `${e.name}: ${e.message}` };
  }
});

ipcMain.handle('devices', () => probeDevices());
ipcMain.handle('start', (_e, options) => startWorker(options || {}));
ipcMain.handle('stop', () => stopWorker());
ipcMain.on('win-close', () => { stopWorker(); if (win) win.close(); });
ipcMain.on('win-minimize', () => { if (win) win.minimize(); });
ipcMain.on('open-url', (_e, url) => { try { shell.openExternal(url); } catch (e) {} });
