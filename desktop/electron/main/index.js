const { app, BrowserWindow, ipcMain } = require("electron");
const path = require("path");
const { spawn } = require("child_process");
const { registerIpcHandlers } = require("../ipc/handlers");

let mainWindow = null;
let backendProcess = null;

const isDev = !app.isPackaged;
const BACKEND_URL = "http://127.0.0.1:8742";

function startPackagedBackend() {
  if (isDev) return;
  const backendDir = path.join(process.resourcesPath, "backend");
  const pythonBin = process.platform === "win32" ? "python.exe" : "python3";
  backendProcess = spawn(
    pythonBin,
    ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8742"],
    {
      cwd: backendDir,
      stdio: "ignore",
      windowsHide: true,
    }
  );
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1480,
    height: 920,
    minWidth: 1200,
    minHeight: 760,
    backgroundColor: "#080B10",
    title: "JANUS — Digital Investigation Management System",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "../preload/index.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
    },
  });

  if (isDev) {
    mainWindow.loadURL("http://localhost:5173");
  } else {
    mainWindow.loadFile(path.join(__dirname, "../../frontend/dist/index.html"));
  }

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

app.whenReady().then(() => {
  startPackagedBackend();
  registerIpcHandlers(ipcMain, () => mainWindow, BACKEND_URL);
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on("window-all-closed", () => {
  if (backendProcess) {
    backendProcess.kill();
    backendProcess = null;
  }
  if (process.platform !== "darwin") {
    app.quit();
  }
});
