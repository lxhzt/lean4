export interface OpenedLeanFile {
  filePath: string;
  fileName: string;
  content: string;
}

export interface SavedLeanFile {
  filePath: string;
  fileName: string;
}

export interface LeanDesktopBridge {
  openFile(): Promise<OpenedLeanFile | null>;
  saveFile(payload: {
    filePath?: string | null;
    fileName: string;
    content: string;
  }): Promise<SavedLeanFile | null>;
  windowAction(action: "minimize" | "toggle-maximize" | "close"): Promise<void>;
  isMaximized(): Promise<boolean>;
}

declare global {
  interface Window {
    leanDesktop?: LeanDesktopBridge;
  }
}

export interface DemoVerificationResult {
  kind: "demo";
  elapsedMs: number;
  output: string;
  goals: string[];
  diagnostics: string[];
}

/**
 * This is deliberately a mock service. The UI must not present its output as
 * a real Lean proof result. A real Python/Lean adapter can implement the same
 * boundary later without changing the React components.
 */
export const demoProofService = {
  async verify(_source: string): Promise<DemoVerificationResult> {
    const started = Date.now();
    await new Promise((resolve) => window.setTimeout(resolve, 550));
    return {
      kind: "demo",
      elapsedMs: Date.now() - started,
      output: [
        "[UI SHOWCASE] Verify command received.",
        "No Lean process was started.",
        "No theorem was compiled or checked.",
        "Connect the production Lean bridge to enable real verification."
      ].join("\n"),
      goals: [],
      diagnostics: ["Lean backend is not connected in this showcase."]
    };
  }
};
