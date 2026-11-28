import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Badge,
  Button,
  Divider,
  FluentProvider,
  Input,
  Tab,
  TabList,
  Text,
  Tooltip,
  webDarkTheme,
  webLightTheme
} from "@fluentui/react-components";
import { MonacoEditor } from "./MonacoEditor";
import { demoProofService } from "./bridge";

type ThemeMode = "dark" | "light";
type BottomPanel = "output" | "problems" | "proof";

const initialFiles: Record<string, string> = {
  "Main.lean": `import Mathlib

namespace Classroom

theorem add_comm_example (a b : Nat) : a + b = b + a := by
  omega

theorem simple_arithmetic : 1 + 1 = 2 := by
  norm_num

theorem implication_example (P Q : Prop) :
    (P → Q) → P → Q := by
  intro h hp
  exact h hp

end Classroom
`,
  "Arithmetic.lean": `import Mathlib

namespace Classroom.Arithmetic

theorem add_zero_example (n : Nat) : n + 0 = n := by
  omega

theorem multiply_by_one (n : Nat) : n * 1 = n := by
  simp

end Classroom.Arithmetic
`,
  "Logic.lean": `import Mathlib

namespace Classroom.Logic

theorem modus_ponens (P Q : Prop) :
    (P → Q) → P → Q := by
  intro h hp
  exact h hp

theorem and_comm (P Q : Prop) : P ∧ Q ↔ Q ∧ P := by
  constructor
  · intro h
    exact ⟨h.2, h.1⟩
  · intro h
    exact ⟨h.2, h.1⟩

end Classroom.Logic
`,
  "Induction.lean": `import Mathlib

namespace Classroom.Induction

theorem zero_add (n : Nat) : 0 + n = n := by
  induction n with
  | zero => rfl
  | succ n ih => simp [ih]

end Classroom.Induction
`
};

const fileGroups = [
  { title: "CLASSROOM", files: ["Main.lean", "Arithmetic.lean", "Logic.lean"] },
  { title: "EXAMPLES", files: ["Induction.lean"] }
];

const glyphPaths: Record<string, string> = {
  logo: "M4 18 10 5l4 9 4-9 6 13M7 18h14",
  files: "M3.5 5.5h7l2 2h8v11h-17z",
  search: "M15.5 15.5 21 21M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0Z",
  git: "M12 3v18M6 7l6-4 6 4M6 17l6 4 6-4",
  extensions: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  settings: "M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7ZM19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 0 0-2-1.2L14.2 3h-4.4l-.4 2.6a7 7 0 0 0-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 0 0 0 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 0 0 2 1.2l.4 2.6h4.4l.4-2.6a7 7 0 0 0 2-1.2l2.3.9 2-3.4-2-1.5A7 7 0 0 0 19 12Z",
  plus: "M12 5v14M5 12h14",
  folder: "M3.5 6h7l2 2h8v11h-17z",
  file: "M6 3.5h8l4 4V20H6zM14 3.5V8h4",
  save: "M4 4h14l2 2v14H4zM8 4v6h8V4M8 20v-6h8v6",
  play: "m8 5 11 7-11 7z",
  stop: "M6 6h12v12H6z",
  chevron: "m9 18 6-6-6-6",
  close: "m6 6 12 12M18 6 6 18",
  minimize: "M5 12h14",
  maximize: "M5 5h14v14H5z",
  terminal: "m5 7 5 5-5 5M12 17h7",
  check: "m5 12 4 4L19 6",
  sun: "M12 3v2m0 14v2M3 12h2m14 0h2M5.6 5.6 7 7m10 10 1.4 1.4m0-12.8L17 7M7 17l-1.4 1.4M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
  moon: "M20 14.2A8.2 8.2 0 0 1 9.8 4 8.3 8.3 0 1 0 20 14.2Z",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  book: "M4 4.5A2.5 2.5 0 0 1 6.5 2H20v18H6.5A2.5 2.5 0 0 1 4 17.5zM4 17.5A2.5 2.5 0 0 1 6.5 15H20",
  info: "M12 11v5m0-9h.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"
};

function Glyph({ name, size = 16 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true">
      <path d={glyphPaths[name] || glyphPaths.info} />
    </svg>
  );
}

function WindowButton({ label, glyph, action, danger = false }: {
  label: string; glyph: string; action: "minimize" | "toggle-maximize" | "close"; danger?: boolean;
}) {
  return (
    <button className={"window-control" + (danger ? " window-control-close" : "")}
      aria-label={label} title={label}
      onClick={() => void window.leanDesktop?.windowAction(action)}>
      <Glyph name={glyph} size={13} />
    </button>
  );
}

export function App() {
  const [themeMode, setThemeMode] = useState<ThemeMode>("dark");
  const [contents, setContents] = useState<Record<string, string>>(initialFiles);
  const [activeFile, setActiveFile] = useState("Main.lean");
  const [openTabs, setOpenTabs] = useState<string[]>(["Main.lean"]);
  const [dirtyFiles, setDirtyFiles] = useState<Set<string>>(new Set());
  const [filePaths, setFilePaths] = useState<Record<string, string>>({});
  const [search, setSearch] = useState("");
  const [bottomPanel, setBottomPanel] = useState<BottomPanel>("output");
  const [bottomOpen, setBottomOpen] = useState(true);
  const [explorerOpen, setExplorerOpen] = useState(true);
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [isVerifying, setIsVerifying] = useState(false);
  const [output, setOutput] = useState(
    "Lean Proof Studio UI Showcase\n\nThis is a visual prototype. No Lean process is connected.\nOpen a .lean file or edit the sample in the centre panel."
  );
  const [cursor, setCursor] = useState({ line: 1, column: 1 });
  const [showSettings, setShowSettings] = useState(false);
  const [notice, setNotice] = useState("UI preview only · proof engine disconnected");

  const isDark = themeMode === "dark";
  const activeCode = contents[activeFile] ?? "";

  const onEditorChange = useCallback((value: string) => {
    setContents((old) => ({ ...old, [activeFile]: value }));
    setDirtyFiles((old) => new Set(old).add(activeFile));
  }, [activeFile]);

  const onCursorChange = useCallback((line: number, column: number) => {
    setCursor({ line, column });
  }, []);

  const selectFile = useCallback((name: string) => {
    setContents((old) => old[name] === undefined ? { ...old, [name]: "import Mathlib\n\n" } : old);
    setOpenTabs((old) => old.includes(name) ? old : [...old, name]);
    setActiveFile(name);
  }, []);

  const closeTab = (name: string) => {
    if (openTabs.length === 1) return;
    const next = openTabs.filter((item) => item !== name);
    setOpenTabs(next);
    if (activeFile === name) setActiveFile(next[next.length - 1]);
  };

  const newFile = () => {
    let n = 1;
    let name = "Untitled.lean";
    while (contents[name] !== undefined) {
      n += 1;
      name = "Untitled " + n + ".lean";
    }
    setContents((old) => ({ ...old, [name]: "import Mathlib\n\n" }));
    setOpenTabs((old) => [...old, name]);
    setActiveFile(name);
    setDirtyFiles((old) => new Set(old).add(name));
  };

  const openFile = async () => {
    if (!window.leanDesktop) {
      setNotice("Open is available in the desktop build.");
      return;
    }
    try {
      const result = await window.leanDesktop.openFile();
      if (!result) return;
      setContents((old) => ({ ...old, [result.fileName]: result.content }));
      setFilePaths((old) => ({ ...old, [result.fileName]: result.filePath }));
      setOpenTabs((old) => old.includes(result.fileName) ? old : [...old, result.fileName]);
      setActiveFile(result.fileName);
      setDirtyFiles((old) => {
        const next = new Set(old);
        next.delete(result.fileName);
        return next;
      });
      setNotice("Opened " + result.fileName);
    } catch (error) {
      setNotice("Open failed: " + String(error));
    }
  };

  const saveFile = async () => {
    if (!window.leanDesktop) {
      setNotice("Save is available in the desktop build.");
      return;
    }
    try {
      const result = await window.leanDesktop.saveFile({
        filePath: filePaths[activeFile] || null,
        fileName: activeFile,
        content: activeCode
      });
      if (!result) return;
      setFilePaths((old) => ({ ...old, [activeFile]: result.filePath }));
      setDirtyFiles((old) => {
        const next = new Set(old);
        next.delete(activeFile);
        return next;
      });
      setNotice("Saved " + result.fileName);
    } catch (error) {
      setNotice("Save failed: " + String(error));
    }
  };

  const verify = async () => {
    if (isVerifying) return;
    setIsVerifying(true);
    setBottomOpen(true);
    setBottomPanel("output");
    setNotice("Demo interaction running · no Lean process");
    setOutput("[UI SHOWCASE] Verify requested…\nNo Lean process has been started.");
    try {
      const result = await demoProofService.verify(activeCode);
      setOutput(result.output + "\n\nElapsed UI demo time: " + result.elapsedMs + " ms");
      setNotice("Demo complete · proof was not checked");
    } finally {
      setIsVerifying(false);
    }
  };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault();
        void saveFile();
      }
      if (event.key === "F5") {
        event.preventDefault();
        void verify();
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "n") {
        event.preventDefault();
        newFile();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const filteredGroups = useMemo(() => fileGroups.map((group) => ({
    ...group,
    files: group.files.filter((name) => name.toLowerCase().includes(search.toLowerCase()))
  })).filter((group) => group.files.length > 0), [search]);

  const openThemeSettings = () => setShowSettings(true);

  return (
    <FluentProvider theme={isDark ? webDarkTheme : webLightTheme} className="fluent-root">
      <div className="app-shell" data-theme={themeMode}>
        <header className="titlebar">
          <div className="brand-lockup">
            <div className="brand-mark"><Glyph name="logo" size={22} /></div>
            <div className="brand-copy">
              <div className="brand-name">Lean Proof Studio</div>
              <div className="brand-caption">LOCAL MATHEMATICS WORKSPACE</div>
            </div>
          </div>

          <nav className="menubar" aria-label="Application menu">
            <button onClick={newFile}>File</button>
            <button onClick={() => setNotice("Edit menu · standard editor shortcuts")}>Edit</button>
            <button onClick={() => setBottomOpen((value) => !value)}>View</button>
            <button onClick={() => setNotice("Navigate · choose a file from Explorer")}>Navigate</button>
            <button onClick={() => setShowSettings(true)}>Help</button>
          </nav>

          <div className="titlebar-centre">
            <span className="project-dot" />
            <span>Classroom</span>
            <span className="titlebar-separator">/</span>
            <span className="titlebar-muted">Lean 4 · Mathlib</span>
          </div>

          <div className="titlebar-right">
            <Badge appearance="tint" color="warning" size="small">SHOWCASE</Badge>
            <span className="titlebar-status">ENGINE OFFLINE</span>
          </div>
          <div className="window-controls">
            <WindowButton label="Minimize" glyph="minimize" action="minimize" />
            <WindowButton label="Maximize" glyph="maximize" action="toggle-maximize" />
            <WindowButton label="Close" glyph="close" action="close" danger />
          </div>
        </header>

        <div className="commandbar">
          <div className="command-group">
            <Tooltip content="New file · Ctrl+N" relationship="label">
              <Button appearance="subtle" size="small" icon={<Glyph name="plus" />}
                onClick={newFile}>New</Button>
            </Tooltip>
            <Tooltip content="Open Lean source · Ctrl+O" relationship="label">
              <Button appearance="subtle" size="small" icon={<Glyph name="folder" />}
                onClick={() => void openFile()}>Open</Button>
            </Tooltip>
            <Tooltip content="Save file · Ctrl+S" relationship="label">
              <Button appearance="subtle" size="small" icon={<Glyph name="save" />}
                onClick={() => void saveFile()}>Save</Button>
            </Tooltip>
            <Divider vertical className="toolbar-divider" />
            <Button appearance="primary" size="small" icon={<Glyph name="play" />}
              onClick={() => void verify()} disabled={isVerifying}>
              {isVerifying ? "Demo running…" : "Verify proof"}
            </Button>
            <Button appearance="subtle" size="small" icon={<Glyph name="terminal" />}
              onClick={() => { setBottomOpen(true); setBottomPanel("output"); }}>
              Output
            </Button>
            <Tooltip content="Show or hide proof inspector" relationship="label">
              <Button appearance="subtle" size="small" icon={<Glyph name="book" />}
                onClick={() => setInspectorOpen((value) => !value)}>
                {inspectorOpen ? "Hide inspector" : "Inspector"}
              </Button>
            </Tooltip>
          </div>
          <div className="command-spacer" />
          <Badge appearance="outline" color="warning" size="small">Lean backend not connected</Badge>
          <Tooltip content="Toggle light / dark appearance" relationship="label">
            <Button appearance="subtle" size="small" icon={<Glyph name={isDark ? "sun" : "moon"} />}
              onClick={() => setThemeMode(isDark ? "light" : "dark")}>
              {isDark ? "Light" : "Dark"}
            </Button>
          </Tooltip>
          <Tooltip content="Settings" relationship="label">
            <Button appearance="subtle" size="small" icon={<Glyph name="settings" />}
              onClick={openThemeSettings} />
          </Tooltip>
        </div>

        <div className="workspace">
          <aside className="activity-rail">
            <Tooltip content="Explorer" relationship="label">
              <button className={"activity-button " + (explorerOpen ? "active" : "")}
                onClick={() => setExplorerOpen((value) => !value)}>
                <Glyph name="files" size={20} />
              </button>
            </Tooltip>
            <Tooltip content="Search" relationship="label">
              <button className="activity-button" onClick={() => setSearch("")}>
                <Glyph name="search" size={20} />
              </button>
            </Tooltip>
            <Tooltip content="Source control (preview)" relationship="label">
              <button className="activity-button" onClick={() => setNotice("Source control is not part of this UI-only prototype.")}>
                <Glyph name="git" size={20} />
              </button>
            </Tooltip>
            <div className="activity-spacer" />
            <Tooltip content="Settings" relationship="label">
              <button className="activity-button" onClick={openThemeSettings}>
                <Glyph name="settings" size={20} />
              </button>
            </Tooltip>
          </aside>

          {explorerOpen && (
            <aside className="explorer-pane">
              <div className="pane-heading">
                <span>EXPLORER</span>
                <Button appearance="subtle" size="small" icon={<Glyph name="more" />} />
              </div>
              <div className="project-heading">
                <div className="project-icon">∑</div>
                <div className="project-details">
                  <Text weight="semibold" size={300}>Classroom</Text>
                  <span>Lean 4 project</span>
                </div>
                <Badge appearance="tint" color="success">LOCAL</Badge>
              </div>
              <div className="explorer-search">
                <Input size="small" value={search} onChange={(_, data) => setSearch(data.value)}
                  placeholder="Filter files…" contentBefore={<Glyph name="search" size={14} />} />
              </div>
              <div className="file-tree">
                {filteredGroups.map((group) => (
                  <div className="file-group" key={group.title}>
                    <div className="file-group-title">
                      <Glyph name="chevron" size={12} />
                      {group.title}
                    </div>
                    {group.files.map((name) => (
                      <button key={name}
                        className={"file-row " + (activeFile === name ? "selected" : "")}
                        onClick={() => selectFile(name)}>
                        <span className="lean-file-icon">◇</span>
                        <span className="file-name">{name}</span>
                        {dirtyFiles.has(name) && <span className="dirty-dot" />}
                      </button>
                    ))}
                  </div>
                ))}
              </div>
              <div className="explorer-footer">
                <div className="runtime-row">
                  <span className="runtime-led" />
                  <span>Lean runtime</span>
                  <Badge appearance="tint" color="warning" size="small">Not linked</Badge>
                </div>
                <div className="runtime-row">
                  <span className="runtime-led muted" />
                  <span>Mathlib</span>
                  <span className="runtime-caption">Preview only</span>
                </div>
              </div>
            </aside>
          )}

          <main className="editor-workspace">
            <div className="editor-toolbar">
              <div className="breadcrumbs">
                <span>Classroom</span><Glyph name="chevron" size={12} />
                <span>{activeFile}</span><Glyph name="chevron" size={12} />
                <span className="breadcrumb-current">Lean source</span>
              </div>
              <div className="editor-toolbar-actions">
                <span className="editor-language">LEAN 4</span>
                <Button appearance="subtle" size="small" icon={<Glyph name="more" />} />
              </div>
            </div>

            <div className="tab-strip">
              <TabList selectedValue={activeFile}
                onTabSelect={(_, data) => setActiveFile(String(data.value))}
                size="small" appearance="subtle">
                {openTabs.map((name) => (
                  <Tab key={name} value={name}>
                    <span className="tab-content">
                      <span className="tab-file-icon">◇</span>
                      <span>{name}</span>
                      {dirtyFiles.has(name) && <span className="tab-dirty-dot" />}
                      <span className="tab-close" onClick={(event) => {
                        event.stopPropagation();
                        closeTab(name);
                      }}>×</span>
                    </span>
                  </Tab>
                ))}
              </TabList>
            </div>

            <div className="editor-area">
              <MonacoEditor key={activeFile} fileName={activeFile} value={activeCode}
                theme={themeMode} onChange={onEditorChange} onCursorChange={onCursorChange} />
            </div>

            {bottomOpen && (
              <section className="bottom-panel">
                <div className="bottom-panel-header">
                  <div className="bottom-tabs">
                    <button className={bottomPanel === "problems" ? "chosen" : ""}
                      onClick={() => setBottomPanel("problems")}>PROBLEMS <span className="tab-count">0</span></button>
                    <button className={bottomPanel === "output" ? "chosen" : ""}
                      onClick={() => setBottomPanel("output")}>OUTPUT</button>
                    <button className={bottomPanel === "proof" ? "chosen" : ""}
                      onClick={() => setBottomPanel("proof")}>PROOF LOG</button>
                  </div>
                  <div className="bottom-actions">
                    <span>SHOWCASE SESSION</span>
                    <Button appearance="subtle" size="small" icon={<Glyph name="close" />}
                      onClick={() => setBottomOpen(false)} />
                  </div>
                </div>
                <div className="bottom-panel-content">
                  {bottomPanel === "output" && <pre>{output}</pre>}
                  {bottomPanel === "problems" && (
                    <div className="empty-state">
                      <Glyph name="check" size={18} />
                      <span>No diagnostics available — Lean is not connected.</span>
                    </div>
                  )}
                  {bottomPanel === "proof" && (
                    <div className="empty-state">
                      <Glyph name="info" size={18} />
                      <span>Proof goals will appear here after a real Lean session is connected.</span>
                    </div>
                  )}
                </div>
              </section>
            )}
          </main>

          {inspectorOpen && (
            <aside className="inspector-pane">
              <div className="pane-heading">
                <span>PROOF INSPECTOR</span>
                <Button appearance="subtle" size="small" icon={<Glyph name="more" />} />
              </div>
              <section className="inspector-section status-card">
                <div className="section-title-row">
                  <Text weight="semibold" size={300}>Proof status</Text>
                  <Badge appearance="filled" color="warning">NOT CONNECTED</Badge>
                </div>
                <div className="status-message">
                  <div className="status-symbol"><Glyph name="info" size={17} /></div>
                  <div>
                    <strong>Awaiting Lean runtime</strong>
                    <span>This showcase does not check proofs.</span>
                  </div>
                </div>
              </section>

              <section className="inspector-section">
                <div className="section-title-row">
                  <Text weight="semibold" size={300}>Verification summary</Text>
                  <span className="section-kicker">LIVE DATA</span>
                </div>
                <div className="summary-grid">
                  <div className="summary-cell"><strong>—</strong><span>Theorems</span></div>
                  <div className="summary-cell"><strong>—</strong><span>Checked</span></div>
                  <div className="summary-cell"><strong>—</strong><span>Warnings</span></div>
                </div>
                <div className="summary-footnote">No verification session is active.</div>
              </section>

              <section className="inspector-section goal-section">
                <div className="section-title-row">
                  <Text weight="semibold" size={300}>Current goal</Text>
                  <Badge appearance="tint" color="informative">EXAMPLE</Badge>
                </div>
                <div className="goal-name">add_comm_example</div>
                <div className="goal-expression">a + b = b + a</div>
                <div className="goal-meta">Illustrative goal · not read from Lean</div>
              </section>

              <section className="inspector-section">
                <div className="section-title-row">
                  <Text weight="semibold" size={300}>Axiom dependencies</Text>
                  <span className="section-kicker">AUDIT</span>
                </div>
                <div className="audit-placeholder">
                  <Glyph name="info" size={16} />
                  <span>Dependencies will be listed after proof checking is connected.</span>
                </div>
              </section>

              <section className="inspector-section diagnostics-section">
                <div className="section-title-row">
                  <Text weight="semibold" size={300}>Diagnostics</Text>
                  <Badge appearance="tint" color="subtle">0 loaded</Badge>
                </div>
                <div className="diagnostic-line">
                  <span className="diagnostic-led" />
                  <span>Waiting for compiler messages</span>
                </div>
              </section>

              <div className="inspector-bottom">
                <Button appearance="primary" size="large" icon={<Glyph name="play" />}
                  onClick={() => void verify()} disabled={isVerifying}>
                  {isVerifying ? "Running demo…" : "Verify proof"}
                </Button>
                <span>F5 · Demonstration only</span>
              </div>
            </aside>
          )}
        </div>

        <footer className="statusbar">
          <div className="status-left">
            <span className="status-item"><span className="status-dot amber" /> UI PREVIEW</span>
            <span className="status-item">{notice}</span>
          </div>
          <div className="status-right">
            <span>Ln {cursor.line}, Col {cursor.column}</span>
            <span>Spaces: 2</span>
            <span>UTF-8</span>
            <span>Lean 4</span>
          </div>
        </footer>

        {showSettings && (
          <div className="settings-backdrop" onMouseDown={() => setShowSettings(false)}>
            <div className="settings-dialog" onMouseDown={(event) => event.stopPropagation()}>
              <div className="settings-heading">
                <div>
                  <Text weight="semibold" size={500}>Appearance</Text>
                  <div className="settings-subtitle">Lean Proof Studio UI Showcase</div>
                </div>
                <Button appearance="subtle" icon={<Glyph name="close" />}
                  onClick={() => setShowSettings(false)} />
              </div>
              <Divider />
              <div className="setting-row">
                <div>
                  <strong>Dark workspace</strong>
                  <span>Switch between the graphite and light workspace themes.</span>
                </div>
                <Button appearance={isDark ? "primary" : "secondary"} size="small"
                  onClick={() => setThemeMode(isDark ? "light" : "dark")}>
                  {isDark ? "Dark" : "Light"}
                </Button>
              </div>
              <div className="setting-note">
                The editor, project explorer, proof inspector and status bar follow the selected theme.
                Real Lean verification is intentionally disabled in this standalone showcase.
              </div>
              <div className="settings-footer">
                <Button appearance="primary" onClick={() => setShowSettings(false)}>Done</Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </FluentProvider>
  );
}
