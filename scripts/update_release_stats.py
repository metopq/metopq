"""Auto-update live published GitHub release count & table in profile README.md."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "metopq")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README_PATH = Path("README.md")
START = "<!-- LIVE-RELEASES:START -->"
END = "<!-- LIVE-RELEASES:END -->"


def gh_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-release-tracker",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_all_repos(username: str) -> list[dict]:
    repos: list[dict] = []
    page = 1
    while True:
        batch = gh_get(
            f"https://api.github.com/users/{username}/repos?per_page=100&page={page}&type=owner"
        )
        if not batch:
            break
        repos.extend(r for r in batch if not r.get("fork") and not r.get("archived"))
        if len(batch) < 100:
            break
        page += 1
    return repos


def main() -> int:
    repos = fetch_all_repos(USERNAME)
    release_rows: list[tuple[str, str, str, str, int]] = []
    total_releases = 0

    for repo in repos:
        name = repo.get("name", "")
        if not name:
            continue
        stars = int(repo.get("stargazers_count") or 0)
        try:
            releases = gh_get(
                f"https://api.github.com/repos/{USERNAME}/{name}/releases?per_page=100"
            )
        except urllib.error.HTTPError as exc:
            print(f"[WARN] Skipping {name} releases (HTTP {exc.code})")
            continue
        except Exception as exc:
            print(f"[WARN] Skipping {name} releases ({exc})")
            continue

        published = [r for r in releases if not r.get("draft") and not r.get("prerelease")]
        if not published:
            continue
        total_releases += len(published)
        latest = published[0]
        tag = latest.get("tag_name") or "latest"
        date = (latest.get("published_at") or "")[:10]
        url = latest.get("html_url") or repo.get("html_url", "")
        release_rows.append((date, name, tag, url, stars))

    release_rows.sort(reverse=True)
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    b1 = f"https://img.shields.io/badge/Published_Releases-{total_releases}-orange?style=for-the-badge&logo=github"
    b2 = f"https://img.shields.io/badge/Released_Repos-{len(release_rows)}-blue?style=for-the-badge&logo=github"
    badges = f"[{b1}] [{b2}]"

    lines = [
        START,
        badges,
        "",
        "| Repository | Latest Release | Published | Stars |",
        "| --- | --- | --- | --- |",
    ]
    for date, name, tag, url, stars in release_rows:
        repo_url = f"https://github.com/{USERNAME}/{name}"
        lines.append(f"| [`{name}`]({repo_url}) | [`{tag}`]({url}) | `{date}` | `{stars}` |")
    lines.append("")
    lines.append(f"*Auto-synced from GitHub API on `{updated}`.*")
    lines.append(END)
    block = "\n".join(lines)

    readme = README_PATH.read_text(encoding="utf-8") if README_PATH.exists() else f"# {USERNAME}\n"
    if START in readme and END in readme:
        new_readme = re.sub(
            rf"{re.escape(START)}.*?{re.escape(END)}",
            lambda _: block,
            readme,
            flags=re.S,
        )
    else:
        new_readme = readme.rstrip() + "\n\n## Live Published Releases\n\n" + block + "\n"

    if new_readme != readme:
        README_PATH.write_text(new_readme, encoding="utf-8")
        print(f"[OK] Updated README.md: {total_releases} total releases across {len(release_rows)} repos.")
    else:
        print(f"[OK] No change: {total_releases} total releases across {len(release_rows)} repos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())