

let registered = false;

export function registerLeanLanguage(monaco: typeof import("monaco-editor")) {
  if (registered) return;
  registered = true;

  monaco.languages.register({ id: "lean4" });
  monaco.languages.setLanguageConfiguration("lean4", {
    comments: {
      lineComment: "--",
      blockComment: ["/-", "-/"]
    },
    brackets: [
      ["{", "}"],
      ["[", "]"],
      ["(", ")"],
      ["⟨", "⟩"]
    ],
    autoClosingPairs: [
      { open: "(", close: ")" },
      { open: "[", close: "]" },
      { open: "{", close: "}" },
      { open: "⟨", close: "⟩" },
      { open: "\"", close: "\"" }
    ],
    surroundingPairs: [
      { open: "(", close: ")" },
      { open: "[", close: "]" },
      { open: "{", close: "}" },
      { open: "⟨", close: "⟩" }
    ]
  });

  monaco.languages.setMonarchTokensProvider("lean4", {
    defaultToken: "",
    keywords: [
      "import", "open", "namespace", "end", "section", "theorem", "lemma",
      "example", "def", "abbrev", "opaque", "axiom", "constant", "structure",
      "inductive", "class", "instance", "where", "private", "protected",
      "noncomputable", "deriving", "by", "intro", "intros", "exact", "apply",
      "simp", "simp_all", "rw", "rfl", "omega", "norm_num", "ring", "linarith",
      "aesop", "assumption", "constructor", "cases", "induction", "left",
      "right", "rcases", "obtain", "have", "show", "calc", "fun", "match",
      "with", "if", "then", "else", "let", "do", "return", "sorry", "admit"
    ],
    typeKeywords: [
      "Nat", "Int", "Bool", "Prop", "Type", "Sort", "String", "List",
      "Option", "Fin", "Set", "Array", "Unit", "True", "False", "And",
      "Or", "Not", "Exists", "Forall"
    ],
    operators: [
      "=", ">", "<", "≤", "≥", "→", "←", "↔", "∧", "∨", "¬", "∀",
      "∃", "∈", "∉", "⊆", "⊂", "≠", "+", "-", "*", "/", "^", ":"
    ],
    tokenizer: {
      root: [
        [/--.*$/, "comment"],
        [/\/-/, { token: "comment", next: "@blockComment" }],
        [/"([^"\\]|\\.)*$/, "string.invalid"],
        [/"([^"\\]|\\.)*"/, "string"],
        [/\b\d+\b/, "number"],
        [/[⟨⟩⟦⟧]/, "delimiter.bracket"],
        [/[{}()[\]]/, "@brackets"],
        [/[=><≤≥→←↔∧∨¬∀∃∈∉⊆⊂≠+*/^:-]/, "operator"],
        [/[A-Z][\w']*/, {
          cases: {
            "@typeKeywords": "type.identifier",
            "@default": "type.identifier"
          }
        }],
        [/[a-zA-Z_][\w']*/, {
          cases: {
            "@keywords": "keyword",
            "@default": "identifier"
          }
        }],
        [/[,.;]/, "delimiter"]
      ],
      blockComment: [
        [/[^\/-]+/, "comment"],
        [/\/-/, { token: "comment", next: "@push" }],
        [/-\//, { token: "comment", next: "@pop" }],
        [/[-/]/, "comment"]
      ]
    }
  });

  monaco.editor.defineTheme("lean-studio-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "keyword", foreground: "C6A0F6" },
      { token: "type.identifier", foreground: "78DCE8" },
      { token: "number", foreground: "E7BB6B" },
      { token: "comment", foreground: "71849D", fontStyle: "italic" },
      { token: "string", foreground: "A8D6A0" },
      { token: "operator", foreground: "8DBBFA" }
    ],
    colors: {
      "editor.background": "#0D1420",
      "editor.foreground": "#E6EDF5",
      "editorLineNumber.foreground": "#53647B",
      "editorLineNumber.activeForeground": "#A8B8CC",
      "editorCursor.foreground": "#F2F6FC",
      "editor.selectionBackground": "#254A73",
      "editor.lineHighlightBackground": "#131E2C",
      "editorIndentGuide.background1": "#243247",
      "editorIndentGuide.activeBackground1": "#405A78",
      "editorWidget.background": "#151F2D",
      "editorWidget.border": "#2A3A50"
    }
  });

  monaco.editor.defineTheme("lean-studio-light", {
    base: "vs",
    inherit: true,
    rules: [
      { token: "keyword", foreground: "7848A8" },
      { token: "type.identifier", foreground: "087E91" },
      { token: "number", foreground: "9A6414" },
      { token: "comment", foreground: "758397", fontStyle: "italic" },
      { token: "string", foreground: "397A39" },
      { token: "operator", foreground: "245EAA" }
    ],
    colors: {
      "editor.background": "#FFFFFF",
      "editor.foreground": "#263449",
      "editorLineNumber.foreground": "#9AA7B8",
      "editorLineNumber.activeForeground": "#40536B",
      "editorCursor.foreground": "#245EAA",
      "editor.selectionBackground": "#D8E9FC",
      "editor.lineHighlightBackground": "#F4F7FB",
      "editorIndentGuide.background1": "#E4EAF1",
      "editorIndentGuide.activeBackground1": "#B7C8DA",
      "editorWidget.background": "#FFFFFF",
      "editorWidget.border": "#DCE3EC"
    }
  });
}
