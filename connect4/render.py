"""Drawing the board into the README.

Two rules shape this file.

First, nothing here may emit a literal curly brace. main.py, the chess bot,
runs str.format() over the whole README, so one stray brace anywhere in the
file crashes it on the next move anyone plays. The harness checks this.

Second, a column is only linked when it can actually be played. A link on a
full column, or on any column of a finished game, would promise a move that
the workflow would then have to refuse, which reads as a broken page rather
than as a closed game.
"""

import urllib.parse

import engine

EMPTY = "⚫"  # black circle
RED = "\U0001f534"
YELLOW = "\U0001f7e1"
RED_WON = "\U0001f7e5"  # red square, to mark the winning four
YELLOW_WON = "\U0001f7e8"

PIECES = {"red": RED, "yellow": YELLOW, None: EMPTY}
WINNING = {"red": RED_WON, "yellow": YELLOW_WON}


def _issue_url(owner, repo, title, body):
    query = urllib.parse.urlencode({"title": title, "body": body})
    return "https://github.com/%s/%s/issues/new?%s" % (owner, repo, query)


def move_url(owner, repo, column):
    """The link that plays `column`, as a one-based number for the reader."""
    return _issue_url(
        owner,
        repo,
        "Connect Four: Column %d" % (column + 1),
        "Just submit this issue. The bot plays its reply and closes it.",
    )


def new_game_url(owner, repo):
    return _issue_url(
        owner,
        repo,
        "Connect Four: New game",
        "Just submit this issue to clear the board.",
    )


def board_block(columns, owner, repo):
    """The board as a markdown table, with a link above each live column."""
    grid = engine.cells(columns)
    won = engine.winning_cells(columns)
    over = engine.outcome(columns) is not None
    pos = engine.replay(columns)

    lines = []
    cells = []
    for col in range(engine.WIDTH):
        label = str(col + 1)
        if over or not pos.can_play(col):
            # A finished game, or a full column, keeps its number but loses
            # its link: an offer the workflow would refuse is worse than none.
            cells.append(" %s |" % label)
        else:
            cells.append(" [%s](%s) |" % (label, move_url(owner, repo, col)))
    lines.append("|" + "".join(cells))
    lines.append("|" + ":-:|" * engine.WIDTH)

    for r, row in enumerate(grid):
        cells = []
        for c, who in enumerate(row):
            glyph = WINNING[who] if (r, c) in won else PIECES[who]
            cells.append(" %s |" % glyph)
        lines.append("|" + "".join(cells))

    return "\n".join(lines)


def status_line(columns):
    """One sentence saying where the game stands."""
    result = engine.outcome(columns)
    if result == "red":
        return "Red wins. Open a new game below to play again."
    if result == "yellow":
        return "Yellow wins, so the bot got you. Open a new game below."
    if result == "draw":
        return "A draw, board full. Open a new game below."
    if not columns:
        return "No game running. You are red, and red goes first: pick a column to start."
    return (
        "It is your move. You are red; pick a column above and the bot answers in yellow."
    )


def history_line(columns):
    """How the game got here, for anyone reading the page rather than playing."""
    if not columns:
        return "No moves yet."
    played = ", ".join(str(c + 1) for c in columns)
    return "Moves so far, by column: %s." % played
