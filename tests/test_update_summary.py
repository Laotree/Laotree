import contextlib
import importlib.util
import io
import pathlib
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
from urllib.error import HTTPError

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / ".github" / "scripts" / "update_summary.py"
SPEC = importlib.util.spec_from_file_location("update_summary", MODULE_PATH)
summary = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(summary)

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
CUTOFF = NOW - timedelta(days=30)


def push_event(repo, minutes_ago, event_type="PushEvent"):
    created_at = (NOW - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")
    return {
        "type": event_type,
        "created_at": created_at,
        "repo": {"name": repo},
    }


class SelectRecentReposTest(unittest.TestCase):
    def test_selects_three_most_recent(self):
        events = [
            push_event("owner/oldest", 30),
            push_event("owner/second", 20),
            push_event("owner/third", 10),
            push_event("owner/latest", 5),
        ]

        repos = summary.select_recent_repos(events, CUTOFF)

        self.assertEqual(
            [repo["full_name"] for repo in repos],
            ["owner/latest", "owner/third", "owner/second"],
        )
        self.assertEqual(repos[0]["name"], "latest")
        self.assertEqual(repos[0]["url"], "https://github.com/owner/latest")

    def test_deduplicates_repositories_using_latest_push(self):
        events = [
            push_event("owner/a", 20),
            push_event("owner/b", 10),
            push_event("owner/a", 5),
        ]

        repos = summary.select_recent_repos(events, CUTOFF)

        self.assertEqual([repo["full_name"] for repo in repos], ["owner/a", "owner/b"])
        self.assertEqual(repos[0]["pushed_at"], NOW - timedelta(minutes=5))

    def test_ignores_other_events_old_pushes_and_missing_timestamps(self):
        events = [
            push_event("owner/pr", 5, event_type="PullRequestEvent"),
            push_event("owner/old", 31 * 24 * 60),
            push_event("owner/new", 5),
            {"type": "PushEvent", "repo": {"name": "owner/no-time"}},
        ]

        repos = summary.select_recent_repos(events, CUTOFF)

        self.assertEqual([repo["full_name"] for repo in repos], ["owner/new"])

    def test_returns_empty_without_recent_pushes(self):
        events = [push_event("owner/old", 31 * 24 * 60)]

        self.assertEqual(summary.select_recent_repos(events, CUTOFF), [])


class RenderActivityTest(unittest.TestCase):
    def test_renders_links_on_one_line(self):
        repos = [
            {"name": "nsgo", "url": "https://github.com/Laotree/nsgo"},
            {"name": "tyd", "url": "https://github.com/fdaio/tyd"},
        ]

        activity = summary.render_activity(repos)

        self.assertEqual(
            activity,
            "**Recently pushed:** [nsgo](https://github.com/Laotree/nsgo) · "
            "[tyd](https://github.com/fdaio/tyd)",
        )
        self.assertNotIn("\n", activity)

    def test_renders_fallback_without_repositories(self):
        self.assertEqual(
            summary.render_activity([]),
            "**Recently pushed:** _No public pushes in the last 30 days._",
        )


class ReplaceActivityTest(unittest.TestCase):
    def test_replaces_only_the_marker_block(self):
        content = (
            "# Title\n\n"
            f"{summary.START_MARKER}\nold\n{summary.END_MARKER}\n\n"
            "footer\n"
        )

        updated = summary.replace_activity(
            content,
            "**Recently pushed:** [a](https://github.com/o/a)",
        )

        self.assertTrue(updated.startswith("# Title\n\n"))
        self.assertTrue(updated.endswith("\n\nfooter\n"))
        block = updated.split(summary.START_MARKER, 1)[1].split(summary.END_MARKER, 1)[0]
        non_empty = [line for line in block.splitlines() if line.strip()]
        self.assertEqual(non_empty, ["**Recently pushed:** [a](https://github.com/o/a)"])

    def test_requires_markers(self):
        with self.assertRaises(ValueError):
            summary.replace_activity("no markers", "activity")


class ApiGetTest(unittest.TestCase):
    def test_http_error_raises_runtime_error(self):
        error = HTTPError("https://api.github.com/x", 500, "Server Error", {}, None)
        self.addCleanup(error.close)

        with mock.patch.object(summary, "urlopen", side_effect=error):
            with self.assertRaises(RuntimeError):
                summary.api_get("/x")


class FetchEventsTest(unittest.TestCase):
    def test_fetches_next_page_until_short_page(self):
        first_page = [push_event("owner/a", minutes) for minutes in range(100)]
        second_page = [push_event("owner/b", 100)]

        with mock.patch.object(
            summary, "api_get", side_effect=[first_page, second_page]
        ) as api_get:
            events = summary.fetch_events("owner", CUTOFF)

        self.assertEqual(len(events), 101)
        self.assertEqual(api_get.call_count, 2)

    def test_stops_when_page_reaches_cutoff(self):
        page = [push_event("owner/a", minutes) for minutes in range(99)]
        page.append(push_event("owner/old", 31 * 24 * 60))

        with mock.patch.object(summary, "api_get", return_value=page) as api_get:
            events = summary.fetch_events("owner", CUTOFF)

        self.assertEqual(len(events), 100)
        self.assertEqual(api_get.call_count, 1)

    def test_rejects_unexpected_response(self):
        with mock.patch.object(summary, "api_get", return_value={}):
            with self.assertRaises(RuntimeError):
                summary.fetch_events("owner", CUTOFF)


class MainTest(unittest.TestCase):
    def test_api_failure_does_not_write_readme(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "README.md"
            path.write_text("original\n", encoding="utf-8")

            with mock.patch.object(
                summary, "fetch_events", side_effect=RuntimeError("boom")
            ):
                with mock.patch.object(summary, "README_PATH", str(path)):
                    with contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaises(SystemExit) as raised:
                            summary.main()

            self.assertEqual(raised.exception.code, 1)
            self.assertEqual(path.read_text(encoding="utf-8"), "original\n")

    def test_missing_markers_does_not_write_readme(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "README.md"
            path.write_text("original\n", encoding="utf-8")

            with mock.patch.object(summary, "fetch_events", return_value=[]):
                with mock.patch.object(summary, "README_PATH", str(path)):
                    with contextlib.redirect_stdout(io.StringIO()):
                        with self.assertRaises(SystemExit) as raised:
                            summary.main()

            self.assertEqual(raised.exception.code, 1)
            self.assertEqual(path.read_text(encoding="utf-8"), "original\n")


if __name__ == "__main__":
    unittest.main()
