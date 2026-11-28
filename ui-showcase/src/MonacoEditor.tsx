import { useEffect, useRef } from "react";
import * as monaco from "monaco-editor";
import EditorWorker from "monaco-editor/esm/vs/editor/editor.worker.js?worker";
import { registerLeanLanguage } from "./leanLanguage";

(globalThis as typeof globalThis & {
  MonacoEnvironment?: { getWorker: (_moduleId: string, _label: string) => Worker };
}).MonacoEnvironment = {
  getWorker: () => new EditorWorker()
};

interface MonacoEditorProps {
  fileName: string;
  value: string;
  theme: "dark" | "light";
  onChange: (value: string) => void;
  onCursorChange: (line: number, column: number) => void;
}

export function MonacoEditor({
  fileName,
  value,
  theme,
  onChange,
  onCursorChange
}: MonacoEditorProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const editorRef = useRef<monaco.editor.IStandaloneCodeEditor | null>(null);
  const callbacksRef = useRef({ onChange, onCursorChange });

  useEffect(() => {
    callbacksRef.current = { onChange, onCursorChange };
  }, [onChange, onCursorChange]);

  useEffect(() => {
    if (!hostRef.current) return;

    registerLeanLanguage(monaco);
    const model = monaco.editor.createModel(
      value,
      "lean4",
      monaco.Uri.parse("inmemory://lean/" + encodeURIComponent(fileName))
    );

    const editor = monaco.editor.create(hostRef.current, {
      model,
      theme: theme === "dark" ? "lean-studio-dark" : "lean-studio-light",
      automaticLayout: true,
      fontFamily: "'Cascadia Code', 'JetBrains Mono', Consolas, monospace",
      fontSize: 13,
      lineHeight: 22,
      fontLigatures: true,
      minimap: { enabled: true, scale: 1 },
      padding: { top: 14, bottom: 18 },
      scrollBeyondLastLine: false,
      smoothScrolling: true,
      cursorBlinking: "smooth",
      renderLineHighlight: "all",
      roundedSelection: true,
      wordWrap: "off",
      tabSize: 2,
      insertSpaces: true,
      bracketPairColorization: { enabled: true },
      guides: { indentation: true, bracketPairs: true },
      folding: true,
      glyphMargin: true,
      overviewRulerBorder: false,
      scrollbar: {
        verticalScrollbarSize: 10,
        horizontalScrollbarSize: 10,
        useShadows: false
      }
    });

    const contentListener = editor.onDidChangeModelContent(() => {
      callbacksRef.current.onChange(editor.getValue());
    });
    const cursorListener = editor.onDidChangeCursorPosition((event) => {
      callbacksRef.current.onCursorChange(
        event.position.lineNumber,
        event.position.column
      );
    });

    editorRef.current = editor;
    return () => {
      contentListener.dispose();
      cursorListener.dispose();
      editor.dispose();
      model.dispose();
      editorRef.current = null;
    };
    // The editor model is recreated only when the active file changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fileName]);

  useEffect(() => {
    const editor = editorRef.current;
    if (editor && editor.getValue() !== value) {
      editor.setValue(value);
    }
  }, [value]);

  useEffect(() => {
    monaco.editor.setTheme(theme === "dark" ? "lean-studio-dark" : "lean-studio-light");
  }, [theme]);

  return <div className="monaco-host" ref={hostRef} aria-label={"Lean editor: " + fileName} />;
}
