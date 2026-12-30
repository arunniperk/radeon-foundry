'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('foundry', {
  snapshot: () => ipcRenderer.invoke('foundry:snapshot'),
  server: action => ipcRenderer.invoke('foundry:server', action),
  downloads: (id, profile) => ipcRenderer.invoke('foundry:downloads', id, profile),
  load: (modelId, windowK, standard) => ipcRenderer.invoke('foundry:load', modelId, windowK, standard),
  unload: () => ipcRenderer.invoke('foundry:unload'),
  chat: options => ipcRenderer.invoke('foundry:chat', options),
  cancel: () => ipcRenderer.invoke('foundry:cancel'),
  onDelta(callback) {
    if (typeof callback !== 'function') throw new TypeError('Expected a delta callback');
    const listener = (_event, { text, reasoning }) => callback({ text, reasoning });
    ipcRenderer.on('foundry:delta', listener);
    return () => { ipcRenderer.removeListener('foundry:delta', listener); };
  }
});
