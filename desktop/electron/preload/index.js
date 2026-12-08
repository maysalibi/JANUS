const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("janusAPI", {
  getAppInfo: () => ipcRenderer.invoke("janus:get-app-info"),
  selectFile: (options) => ipcRenderer.invoke("janus:select-file", options),
  selectDirectory: () => ipcRenderer.invoke("janus:select-directory"),
  printCurrentWindow: () => ipcRenderer.invoke("janus:print-window"),
});
