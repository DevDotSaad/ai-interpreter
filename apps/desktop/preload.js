const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('interpreter', {
  devices: () => ipcRenderer.invoke('devices'),
  start: (options) => ipcRenderer.invoke('start', options),
  stop: () => ipcRenderer.invoke('stop'),
  onEvent: (cb) => ipcRenderer.on('worker-event', (_e, data) => cb(data)),
  onLog: (cb) => ipcRenderer.on('worker-log', (_e, line) => cb(line)),
  close: () => ipcRenderer.send('win-close'),
  minimize: () => ipcRenderer.send('win-minimize'),
  openUrl: (url) => ipcRenderer.send('open-url', url),
});
