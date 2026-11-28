theorem identity_nat (n : Nat) : n = n := by
  rfl

theorem and_swap (p q : Prop) (h : p ∧ q) : q ∧ p := by
  constructor
  · exact h.right
  · exact h.left

#check Nat.add_comm
