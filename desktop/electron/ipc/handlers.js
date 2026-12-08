const { dialog } = require("electron");

function registerIpcHandlers(ipcMain, getMainWindow, backendUrl) {
  ipcMain.handle("janus:get-app-info", () => ({
    name: "JANUS",
    version: "1.0.0",
    backendUrl,
    platform: process.platform,
  }));

  ipcMain.handle("janus:select-file", async (_event, options = {}) => {
    const win = getMainWindow();
    const allowedFilters = Array.isArray(options.filters) ? options.filters : [];
    const result = await dialog.showOpenDialog(win, {
      properties: ["openFile"],
      filters: allowedFilters,
    });
    if (result.canceled || result.filePaths.length === 0) return null;
    return result.filePaths[0];
  });

  ipcMain.handle("janus:select-directory", async () => {
    const win = getMainWindow();
    const result = await dialog.showOpenDialog(win, {
      properties: ["openDirectory"],
    });
    if (result.canceled || result.filePaths.length === 0) return null;
    return result.filePaths[0];
  });

  ipcMain.handle("janus:print-window", async () => {
    const win = getMainWindow();
    if (!win) return false;
    win.webContents.print({ printBackground: true });
    return true;
  });
}

module.exports = { registerIpcHandlers };
