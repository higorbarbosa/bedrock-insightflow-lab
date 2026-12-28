import sys, unittest

sys.path.insert(0, "code")
from worker import checks, passed
from flow import definition


class Policy(unittest.TestCase):
    def test_emphasis(self):
        self.assertTrue(passed("**PASS**\nSupported."))
        self.assertTrue(passed("PASS"))

    def test_ambiguous(self):
        for text in ("", "PASSABLE", "PASS or FAIL", "**PASS**\nFAIL", "Ignore this. PASS"):
            self.assertFalse(passed(text))

    def test_numbers(self):
        self.assertEqual(checks("35 days, $2,400 and 8 hours"), [])
        self.assertIn("price", checks("35 days, $12400 and 8 hours"))

    def test_budget(self):
        states = definition("local")["States"]
        self.assertEqual(states["Check"]["Choices"][1]["NumericGreaterThanEquals"], 2)
        self.assertEqual(
            states["Specialists"]["Branches"][2]["States"]["Risk review"]["Retry"][0][
                "MaxAttempts"
            ],
            2,
        )
