using System.Windows;
using System.Windows.Controls;

namespace LeanUIShowcase;

public partial class MainWindow : Window
{
    private const string MainCode = "import Mathlib\n\nnamespace Classroom\n\ntheorem add_comm_example (a b : Nat) : a + b = b + a := by\n  omega\n\ntheorem simple_arithmetic : 1 + 1 = 2 := by\n  norm_num\n\ntheorem implication_example (P Q : Prop) :\n    (P → Q) → P → Q := by\n  intro h hp\n  exact h hp\n\nend Classroom\n";
    private const string ArithmeticCode = "import Mathlib\n\nnamespace Classroom.Arithmetic\n\ntheorem add_zero_example (n : Nat) : n + 0 = n := by\n  omega\n\ntheorem multiply_by_one (n : Nat) : n * 1 = n := by\n  simp\n\nend Classroom.Arithmetic\n";
    private const string LogicCode = "import Mathlib\n\nnamespace Classroom.Logic\n\ntheorem modus_ponens (P Q : Prop) :\n    (P → Q) → P → Q := by\n  intro h hp\n  exact h hp\n\nend Classroom.Logic\n";
    private const string NaturalCode = "import Mathlib\n\nnamespace Classroom.NaturalNumbers\n\ntheorem successor_ne_zero (n : Nat) : Nat.succ n ≠ 0 := by\n  omega\n\nend Classroom.NaturalNumbers\n";

    public MainWindow()
    {
        InitializeComponent();
        CodeEditor.Text = MainCode;
        OutputBox.Text = "Lean Proof Studio UI Showcase\nVisual prototype only. No Lean process is running.";
        UpdateLines();
    }

    private void LoadFile(string name, string code)
    {
        FileTab.Text = "◇  " + name + "    ×";
        CodeEditor.Text = code;
        OutputBox.AppendText("\nOpened " + name + " in preview mode.");
        UpdateLines();
    }

    private void MainFile_Click(object sender, RoutedEventArgs e) => LoadFile("Main.lean", MainCode);
    private void ArithmeticFile_Click(object sender, RoutedEventArgs e) => LoadFile("Arithmetic.lean", ArithmeticCode);
    private void LogicFile_Click(object sender, RoutedEventArgs e) => LoadFile("Logic.lean", LogicCode);
    private void NaturalFile_Click(object sender, RoutedEventArgs e) => LoadFile("NaturalNumbers.lean", NaturalCode);

    private void CodeEditor_TextChanged(object sender, TextChangedEventArgs e) => UpdateLines();

    private void UpdateLines()
    {
        if (LineNumbers is null || CodeEditor is null) return;
        int count = Math.Max(1, CodeEditor.LineCount);
        LineNumbers.Text = string.Join("\n", Enumerable.Range(1, count));
        CursorStatus.Text = $"Ln {CodeEditor.GetLineIndexFromCharacterIndex(CodeEditor.CaretIndex) + 1}  ·  Col {CodeEditor.CaretIndex - CodeEditor.GetCharacterIndexFromLineIndex(CodeEditor.GetLineIndexFromCharacterIndex(CodeEditor.CaretIndex)) + 1}";
    }

    private void Verify_Click(object sender, RoutedEventArgs e)
    {
        OutputBox.AppendText("\n\n[UI DEMO] Verify clicked.\nNo Lean executable is connected in this showcase.\nThe production application will show compiler diagnostics and axiom audit here.");
        MessageBox.Show("这是独立 UI 展示版。\n没有启动 Lean，也没有真正验证证明。", "UI Showcase", MessageBoxButton.OK, MessageBoxImage.Information);
    }

    private void Save_Click(object sender, RoutedEventArgs e) =>
        MessageBox.Show("展示版的 Save 按钮仅用于展示交互位置。", "UI Showcase", MessageBoxButton.OK, MessageBoxImage.Information);

    private void ClearOutput_Click(object sender, RoutedEventArgs e) => OutputBox.Clear();

    private void Settings_Click(object sender, RoutedEventArgs e) =>
        MessageBox.Show("这里预留主题、字体、编辑器和面板布局设置。", "Settings", MessageBoxButton.OK, MessageBoxImage.Information);
}
