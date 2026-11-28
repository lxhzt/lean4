const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("leanDesktop", {
  openFile: () => ipcRenderer.invoke("leanui:open-file"),
  saveFile: (payload) => ipcRenderer.invoke("leanui:save-file", payload),
  windowAction: (action) => ipcRenderer.invoke("leanui:window-action", action),
  isMaximized: () => ipcRenderer.invoke("leanui:is-maximized")
});
