import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class RepoLayoutTest(unittest.TestCase):
    def test_readme_has_activity_markers(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("<!-- ACTIVITY_START -->", readme)
        self.assertIn("<!-- ACTIVITY_END -->", readme)

    def test_monthly_workflow_exists(self):
        workflow = ROOT / ".github" / "workflows" / "monthly-summary.yml"
        self.assertTrue(workflow.is_file())


if __name__ == "__main__":
    unittest.main()
