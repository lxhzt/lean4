"""Named classroom theorems and negative cases; used by the real EXE test."""
CASES = [
    ("simple_norm_num", "passed", """import Mathlib
theorem simple_arithmetic : (1 : Nat) + 1 = 2 := by norm_num
"""),
    ("methods", "passed", """import Mathlib

theorem direct (p q : Prop) (h : p ∧ q) : q ∧ p := by
  exact ⟨h.2, h.1⟩

theorem contradiction_demo (p : Prop) (h : ¬ ¬ p) : p := by
  classical
  by_contra hp
  exact h hp

theorem contrapositive_demo (p q : Prop) (h : ¬ q → ¬ p) : p → q := by
  classical
  contrapose
  exact h

theorem induction_demo (n : Nat) : n + 0 = n := by
  induction n with
  | zero => rfl
  | succ n ih => simp

theorem cases_demo (p q : Prop) (h : p ∨ q) : q ∨ p := by
  rcases h with hp | hq
  · exact Or.inr hp
  · exact Or.inl hq

theorem exists_demo (x : ℝ) : ∃ y : ℝ, y > x := by
  use x + 1
  linarith

theorem iff_demo (p q : Prop) : (p ∧ q) ↔ (q ∧ p) := by
  constructor <;> intro h <;> exact ⟨h.2, h.1⟩

theorem equality_demo (x y : ℝ) (h : x = y) : x + 1 = y + 1 := by rw [h]

theorem calc_demo (a b : ℝ) : a + b - b = a := by
  calc
    a + b - b = a + (b - b) := by ring
    _ = a := by simp

theorem ext_demo (f g : ℕ → ℕ) (h : ∀ n, f n = g n) : f = g := by
  funext n
  exact h n

theorem polynomial (x y : ℝ) : (x + y)^2 = x^2 + 2*x*y + y^2 := by ring
theorem numerical : (2 : ℚ)^3 + 1 = 9 := by norm_num
theorem arithmetic (a b : ℝ) (h : a < b) : a + 1 < b + 1 := by linarith
theorem square_nonneg (x : ℝ) : 0 ≤ x^2 := by positivity
theorem integer_demo (a : ℤ) (h : a > 1) : a ≥ 2 := by omega
theorem aesop_demo (p q : Prop) (h : p ∧ q) : p := by aesop

theorem matrix_demo (A B : Matrix (Fin 2) (Fin 2) ℝ) : A + B = B + A := by
  exact add_comm A B

theorem derivative_demo (x : ℝ) : deriv (fun y : ℝ => y) x = 1 := by
  simp

theorem number_theory_demo : Nat.Prime 7 := by norm_num
"""),
    ("sorry", "incomplete", """import Mathlib
theorem unfinished : False := by sorry
theorem indirect : (1 : ℕ) = 2 := False.elim unfinished
"""),
    ("admit", "incomplete", """import Mathlib
theorem unfinished : False := by admit
"""),
    ("axiom", "extra_axioms", """import Mathlib
axiom fake : False
theorem dependent : (1 : ℕ) = 2 := False.elim fake
"""),
    ("invalid", "failed", """import Mathlib
theorem false_proof : (1 : ℕ) = 2 := by rfl
"""),
    ("no_theorem", "no_theorem", """import Mathlib
#check Nat.add_comm
"""),
]
