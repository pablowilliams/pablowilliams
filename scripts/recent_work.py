"""Rewrites the RECENT WORK block in README.md from the GitHub API.

Standard library only, by deliberate choice: this runs on a schedule in a
workflow and a dependency that breaks takes the profile page with it.

The chess bot (main.py) runs str.format() over the whole README, so a literal
brace anywhere in the file crashes it. Repository names and descriptions are
other people's data as far as this script is concerned, so braces are stripped
at the seam rather than being allowed to propagate into the README.
"""

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

USER = os.environ.get("GH_USER", "pablowilliams")
TOKEN = os.environ.get("GH_TOKEN", "")
BEGIN = "<!-- RECENT WORK:BEGIN -->"
END = "<!-- RECENT WORK:END -->"
COUNT = 6


def api(path):
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "profile-readme-updater",
            **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def clean(text, limit=110):
    """Strip braces and collapse whitespace. Braces would break main.py."""
    text = re.sub(r"[{}]", "", text or "").strip()
    text = re.sub(r"\s+", " ", text)
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def ago(stamp):
    then = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    days = (datetime.now(timezone.utc) - then).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 14:
        return f"{days} days ago"
    if days < 60:
        return f"{days // 7} weeks ago"
    return f"{days // 30} months ago"


def main():
    repos = api(f"/users/{USER}/repos?sort=pushed&per_page=40&type=owner")
    rows = []
    for r in repos:
        if r.get("fork") or r.get("archived") or r["name"] == USER:
            continue
        rows.append(
            "| [{name}]({url}) | {desc} | {when} |".format(
                name=clean(r["name"], 40),
                url=r["html_url"],
                desc=clean(r.get("description") or "—"),
                when=ago(r["pushed_at"]),
            )
        )
        if len(rows) == COUNT:
            break

    if not rows:
        print("no repositories returned; leaving the README alone", file=sys.stderr)
        return 1

    table = "\n".join(
        ["| Project | What it does | Last touched |", "|---|---|---|"] + rows
    )
    stamp = datetime.now(timezone.utc).strftime("%d %B %Y")
    block = f"{BEGIN}\n\n{table}\n\n<sub>Rebuilt from the GitHub API on {stamp}.</sub>\n\n{END}"

    readme = open("README.md", encoding="utf-8").read()
    if BEGIN not in readme or END not in readme:
        print("markers missing from README.md", file=sys.stderr)
        return 1

    updated = re.sub(
        re.escape(BEGIN) + r".*?" + re.escape(END), lambda _: block, readme, flags=re.S
    )
    if updated == readme:
        print("no change")
        return 0
    open("README.md", "w", encoding="utf-8").write(updated)
    print(f"wrote {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
