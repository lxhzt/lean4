const { app, BrowserWindow, protocol, net, ipcMain, dialog } = require("electron");
const fs = require("node:fs/promises");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

protocol.registerSchemesAsPrivileged([
  {
    scheme: "leanui",
    privileges: {
      standard: true,
      secure: true,
      supportFetchAPI: true,
      corsEnabled: true,
      stream: true
    }
  }
]);

let mainWindow = null;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1480,
    height: 940,
    minWidth: 1100,
    minHeight: 700,
    show: false,
    frame: false,
    backgroundColor: "#0b111a",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true
    }
  });

  mainWindow.once("ready-to-show", () => mainWindow.show());
  mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));

  const devUrl = process.env.VITE_DEV_SERVER_URL;
  if (devUrl) {
    mainWindow.loadURL(devUrl);
    mainWindow.webContents.openDevTools({ mode: "detach" });
  } else {
    mainWindow.loadURL("leanui://app/index.html");
  }

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

app.whenReady().then(() => {
  const distRoot = path.resolve(__dirname, "..", "dist");

  protocol.handle("leanui", async (request) => {
    const url = new URL(request.url);
    const relativePath = decodeURIComponent(url.pathname).replace(/^\/+/, "") || "index.html";
    const targetPath = path.resolve(distRoot, relativePath);

    if (!targetPath.startsWith(distRoot + path.sep)) {
      return new Response("Forbidden", { status: 403 });
    }

    try {
      return await net.fetch(pathToFileURL(targetPath).toString());
    } catch {
      return new Response("Not found", { status: 404 });
    }
  });

  ipcMain.handle("leanui:open-file", async () => {
    const result = await dialog.showOpenDialog(mainWindow, {
      properties: ["openFile"],
      filters: [
        { name: "Lean source files", extensions: ["lean"] },
        { name: "All files", extensions: ["*"] }
      ]
    });
    if (result.canceled || !result.filePaths.length) return null;

    const filePath = result.filePaths[0];
    const content = await fs.readFile(filePath, "utf8");
    return { filePath, fileName: path.basename(filePath), content };
  });

  ipcMain.handle("leanui:save-file", async (_event, payload) => {
    let filePath = payload?.filePath || null;
    if (!filePath) {
      const result = await dialog.showSaveDialog(mainWindow, {
        defaultPath: payload?.fileName || "Main.lean",
        filters: [{ name: "Lean source files", extensions: ["lean"] }]
      });
      if (result.canceled || !result.filePath) return null;
      filePath = result.filePath;
    }

    await fs.writeFile(filePath, String(payload?.content ?? ""), "utf8");
    return { filePath, fileName: path.basename(filePath) };
  });

  ipcMain.handle("leanui:window-action", (event, action) => {
    const win = BrowserWindow.fromWebContents(event.sender);
    if (!win) return;
    if (action === "minimize") win.minimize();
    if (action === "toggle-maximize") {
      if (win.isMaximized()) win.unmaximize();
      else win.maximize();
    }
    if (action === "close") win.close();
  });

  ipcMain.handle("leanui:is-maximized", (event) => {
    return BrowserWindow.fromWebContents(event.sender)?.isMaximized() ?? false;
  });

  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
