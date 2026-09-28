const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('interpreter', {
  devices: () => ipcRenderer.invoke('devices'),
  liveMode: (o) => ipcRenderer.invoke('live-mode', o),
  clickThrough: (b) => ipcRenderer.send('click-through', b),
  authStatus: () => ipcRenderer.invoke('auth-status'),
  signIn: (c) => ipcRenderer.invoke('auth-signin', c),
  signUp: (c) => ipcRenderer.invoke('auth-signup', c),
  signOut: () => ipcRenderer.invoke('auth-signout'),
  syncUsage: () => ipcRenderer.invoke('usage-sync'),
  start: (options) => ipcRenderer.invoke('start', options),
  stop: () => ipcRenderer.invoke('stop'),
  command: (cmd) => ipcRenderer.invoke('worker-command', cmd),
  onEvent: (cb) => ipcRenderer.on('worker-event', (_e, data) => cb(data)),
  onLog: (cb) => ipcRenderer.on('worker-log', (_e, line) => cb(line)),
  close: () => ipcRenderer.send('win-close'),
  minimize: () => ipcRenderer.send('win-minimize'),
  openUrl: (url) => ipcRenderer.send('open-url', url),
});
