import io
import unittest
from contextlib import redirect_stdout

from demo_scenarios import main


class DemoScenarioTests(unittest.TestCase):
    def test_all_five_offline_scenarios_pass(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            main()

        result = output.getvalue()
        self.assertEqual(result.count("Scenario result: PASS"), 5)
        self.assertIn("Negative case", result)
        self.assertIn("Edge case", result)


if __name__ == "__main__":
    unittest.main()