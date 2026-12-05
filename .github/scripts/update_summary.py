#!/usr/bin/env python3
"""Fetch the last 30 days of public GitHub activity and update README.md."""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USERNAME = os.environ.get("GITHUB_USERNAME", "Laotree")
README_PATH = os.environ.get("README_PATH", "README.md")
START_MARKER = "<!-- ACTIVITY_START -->"
END_MARKER = "<!-- ACTIVITY_END -->"
RECENT_LIMIT = 3
MAX_PAGES = 3


def api_get(path, params=None):
    url = f"https://api.github.com{path}"
    if params:
        url += "?" + "&".join(f"{key}={value}" for key, value in params.items())
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Laotree-profile-updater",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except HTTPError as error:
        raise RuntimeError(f"GitHub API error {error.code} on {path}") from error
    except URLError as error:
        raise RuntimeError(f"GitHub API request failed on {path}: {error.reason}") from error


def event_time(event):
    created_at = event.get("created_at")
    if not created_at:
        return None
    try:
        return datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except ValueError:
        return None


def select_recent_repos(events, cutoff, limit=RECENT_LIMIT):
    latest = {}
    for event in events:
        if not isinstance(event, dict) or event.get("type") != "PushEvent":
            continue
        pushed_at = event_time(event)
        if pushed_at is None or pushed_at <= cutoff:
            continue
        full_name = (event.get("repo") or {}).get("name")
        if not full_name:
            continue
        previous = latest.get(full_name)
        if previous is None or pushed_at > previous["pushed_at"]:
            latest[full_name] = {
                "full_name": full_name,
                "name": full_name.split("/")[-1],
                "url": f"https://github.com/{full_name}",
                "pushed_at": pushed_at,
            }
    repos = sorted(latest.values(), key=lambda repo: repo["pushed_at"], reverse=True)
    return repos[:limit]


def render_activity(repos):
    if not repos:
        return "**Recently pushed:** _No public pushes in the last 30 days._"
    links = " · ".join(f"[{repo['name']}]({repo['url']})" for repo in repos)
    return f"**Recently pushed:** {links}"


def replace_activity(content, activity):
    pattern = re.compile(
        f"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
        re.DOTALL,
    )
    if not pattern.search(content):
        raise ValueError("activity markers not found in README")
    replacement = f"{START_MARKER}\n{activity}\n{END_MARKER}"
    return pattern.sub(replacement, content, count=1)


def fetch_events(username, cutoff):
    events = []
    for page in range(1, MAX_PAGES + 1):
        batch = api_get(
            f"/users/{username}/events/public",
            {"per_page": "100", "page": str(page)},
        )
        if not isinstance(batch, list):
            raise RuntimeError("unexpected response from GitHub events API")
        events.extend(batch)
        if len(batch) < 100:
            break
        oldest = event_time(batch[-1])
        if oldest is None or oldest <= cutoff:
            break
    return events


def main():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)

    try:
        events = fetch_events(USERNAME, cutoff)
    except RuntimeError as error:
        print(f"Error: {error}")
        raise SystemExit(1)

    repos = select_recent_repos(events, cutoff)
    activity = render_activity(repos)

    with open(README_PATH, encoding="utf-8") as file:
        content = file.read()

    try:
        new_content = replace_activity(content, activity)
    except ValueError as error:
        print(f"Error: {error}")
        raise SystemExit(1)

    with open(README_PATH, "w", encoding="utf-8") as file:
        file.write(new_content)

    print(f"Updated README with {len(repos)} recent repositories")


if __name__ == "__main__":
    main()
