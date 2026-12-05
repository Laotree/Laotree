import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


class ReadmeTest(unittest.TestCase):
    def test_stays_concise(self):
        non_empty = [line for line in README.splitlines() if line.strip()]

        self.assertLessEqual(len(non_empty), 16)
        self.assertLessEqual(len(README.split()), 120)

    def test_has_no_bulky_markdown(self):
        for line in README.splitlines():
            stripped = line.strip()
            self.assertFalse(stripped.startswith("|"), f"table row: {line}")
            self.assertNotEqual(stripped, "---", f"horizontal rule: {line}")
            self.assertNotIn("llp-chart", line)

    def test_activity_block_is_one_line(self):
        block = README.split("<!-- ACTIVITY_START -->", 1)[1].split("<!-- ACTIVITY_END -->", 1)[0]
        non_empty = [line for line in block.splitlines() if line.strip()]

        self.assertEqual(len(non_empty), 1)
        self.assertTrue(non_empty[0].startswith("**Recently pushed:**"))

    def test_public_project_and_blog_links(self):
        expected_links = [
            "https://github.com/Laotree/gomod-size-viewer",
            "https://github.com/Laotree/reproduce_cf20251118",
            "https://github.com/Laotree/amytis",
            "https://Laotree.github.io",
        ]

        for link in expected_links:
            self.assertIn(link, README)
        self.assertNotIn("github.com/Laotree/ime", README)

    def test_has_no_duplicate_name_heading(self):
        self.assertNotIn("# CHENG Rui", README)


if __name__ == "__main__":
    unittest.main()
