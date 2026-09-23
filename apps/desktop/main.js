const { app, BrowserWindow, ipcMain, screen, shell } = require('electron');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const readline = require('readline');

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
  win.loadFile(path.join(__dirname, 'index.html'));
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

  const args = [WORKER, '--from', options.from || 'fr', '--to', options.to || 'en'];
  if (options.noSpeak) args.push('--no-speak');
  if (options.demo) args.push('--demo', options.demo);

  worker = spawn(PYTHON, args, { cwd: REPO, windowsHide: true });

  // One JSON event per line on stdout - no polling, and partial lines are
  // handled by readline rather than by guessing at chunk boundaries.
  readline.createInterface({ input: worker.stdout }).on('line', (line) => {
    const text = line.trim();
    if (!text.startsWith('{')) return;
    try {
      send('worker-event', JSON.parse(text));
    } catch (e) {
      send('worker-event', { type: 'error', component: 'ipc', message: `bad JSON: ${text.slice(0, 120)}` });
    }
  });

  // stderr is logs, not events: surface it without trying to parse it.
  readline.createInterface({ input: worker.stderr }).on('line', (line) => {
    if (line.trim()) send('worker-log', line);
  });

  worker.on('exit', (code) => {
    send('worker-event', { type: 'status', state: 'exited', code });
    worker = null;
  });

  return { ok: true };
}

function stopWorker() {
  if (!worker) return { ok: true };
  try { worker.kill(); } catch (e) {}
  worker = null;
  return { ok: true };
}

app.whenReady().then(createWindow);
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
app.on('before-quit', stopWorker);

ipcMain.handle('start', (_e, options) => startWorker(options || {}));
ipcMain.handle('stop', () => stopWorker());
ipcMain.on('win-close', () => { stopWorker(); if (win) win.close(); });
ipcMain.on('win-minimize', () => { if (win) win.minimize(); });
ipcMain.on('open-url', (_e, url) => { try { shell.openExternal(url); } catch (e) {} });
