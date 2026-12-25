"""Play one move, from an issue title, and write the result back.

Run by .github/workflows/connect4.yml whenever anyone opens an issue titled
"Connect Four: ...". Standard library only, and the only network it touches is
the GitHub API that closes the issue it was given.

The order here matters. The game file is written before the issue is answered,
so a failure to reach the API leaves the board correct rather than leaving a
move that was announced but never recorded.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import bot
import engine
import render
import state

API = "https://api.github.com"

BEGIN = "<!-- CONNECT FOUR:BEGIN -->"
END = "<!-- CONNECT FOUR:END -->"

COLUMN = re.compile(r"^Connect Four:\s*Column\s*([1-7])\s*$", re.IGNORECASE)
NEW = re.compile(r"^Connect Four:\s*New game\s*$", re.IGNORECASE)


def readme_path():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(here), "README.md")


def api(method, path, token, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "connect-four-readme-bot")
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
    return json.loads(body) if body else None


def answer(repo, issue, token, message, label):
    """Comment on the issue, label it and close it. Never fatal."""
    if not (token and issue):
        print(message)
        return
    for method, path, payload in (
        ("POST", "/repos/%s/issues/%s/comments" % (repo, issue), {"body": message}),
        ("POST", "/repos/%s/issues/%s/labels" % (repo, issue), {"labels": [label]}),
        ("PATCH", "/repos/%s/issues/%s" % (repo, issue), {"state": "closed"}),
    ):
        try:
            api(method, path, token, payload)
        except urllib.error.URLError as exc:
            # A failure to tidy the issue must not undo a recorded move.
            print("warning: %s %s failed: %s" % (method, path, exc), file=sys.stderr)


def update_readme(columns, owner, repo_name):
    path = readme_path()
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    if BEGIN not in text or END not in text:
        raise SystemExit("README is missing the Connect Four markers")

    block = "\n\n%s\n\n%s\n\n%s\n\n" % (
        render.status_line(columns),
        render.board_block(columns, owner, repo_name),
        render.history_line(columns),
    )
    if engine.outcome(columns) is not None or not columns:
        block += "[Start a new game](%s)\n\n" % render.new_game_url(owner, repo_name)

    if chr(123) in block or chr(125) in block:
        # The chess bot runs str.format() over the whole README.
        raise SystemExit("refusing to write a brace into the README")

    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(head + BEGIN + block + END + tail)


def main():
    title = (os.environ.get("ISSUE_TITLE") or "").strip()
    issue = os.environ.get("ISSUE_NUMBER")
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY", "pablowilliams/pablowilliams")
    actor = os.environ.get("ISSUE_AUTHOR", "you")
    owner, _, repo_name = repo.partition("/")

    columns = state.read()

    if NEW.match(title):
        state.write([])
        update_readme([], owner, repo_name)
        answer(repo, issue, token,
               "Board cleared. You are red and red goes first, so pick a column "
               "on the profile and I will answer.", "New game")
        return

    match = COLUMN.match(title)
    if not match:
        answer(repo, issue, token,
               "I could not read that as a move. Open an issue titled "
               "`Connect Four: Column 4`, where the number is 1 to 7, or "
               "`Connect Four: New game`. The links on the profile fill the "
               "title in for you.", "invalid")
        return

    column = int(match.group(1)) - 1

    if engine.outcome(columns) is not None:
        answer(repo, issue, token,
               "That game is already finished. Open an issue titled "
               "`Connect Four: New game` to clear the board.", "invalid")
        return

    pos = engine.replay(columns)
    if not pos.can_play(column):
        answer(repo, issue, token,
               "Column %d is full. Pick another one." % (column + 1), "invalid")
        return

    columns = columns + [column]
    result = engine.outcome(columns)
    lines = ["@%s played column %d." % (actor, column + 1)]

    if result is None:
        started = time.monotonic()
        reply = bot.choose_move(columns)
        # Logged so the runner's real search depth is on the record, rather
        # than inferred from a much faster development machine.
        print(
            "searched to depth %d in %.1fs (budget %.0fs)"
            % (bot.last_depth, time.monotonic() - started, bot.BUDGET),
            file=sys.stderr,
        )
        columns = columns + [reply]
        lines.append("I played column %d." % (reply + 1))
        result = engine.outcome(columns)

    if result == "red":
        lines.append("That is four in a row. You win.")
        label = "Red wins"
    elif result == "yellow":
        lines.append("That is four in a row for me. I win.")
        label = "Yellow wins"
    elif result == "draw":
        lines.append("The board is full. A draw.")
        label = "Draw"
    else:
        lines.append("Your move. The board on the profile has the links.")
        label = "In play"

    # The board is recorded before the issue is answered, so a network failure
    # cannot lose a move that has already been announced.
    state.write(columns)
    update_readme(columns, owner, repo_name)
    answer(repo, issue, token, " ".join(lines), label)


if __name__ == "__main__":
    main()
