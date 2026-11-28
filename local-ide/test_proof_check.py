import unittest
from proof_check import classify


class AuditTests(unittest.TestCase):
    def test_standard(self):
        rows = [{"name": "t", "axioms": ["propext", "Classical.choice", "Quot.sound"]}]
        self.assertEqual(classify(rows), "passed")

    def test_sorry(self):
        rows = [{"name": "t", "axioms": ["sorryAx"]}]
        self.assertEqual(classify(rows), "incomplete")

    def test_axiom(self):
        rows = [{"name": "t", "axioms": ["My.fake"]}]
        self.assertEqual(classify(rows), "extra_axioms")

    def test_empty(self):
        self.assertEqual(classify([]), "no_theorem")

    def test_mixed(self):
        rows = [{"name": "t", "axioms": []},
                {"name": "u", "axioms": ["sorryAx"]}]
        self.assertEqual(classify(rows), "incomplete")
        self.assertEqual(rows[0]["status"], "passed")
