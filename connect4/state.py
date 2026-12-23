"""The game on disk: one line, one digit per move.

Keeping the whole game as its move sequence means there is a single fact to
store and no way for a board and a move list to disagree. It also makes the
history readable in a diff, which is the point of running the game in a public
repository at all.

Bad input is rejected here, at the seam, rather than allowed to produce a
nonsense board further in. A file that does not parse stops the run with an
error the workflow log will show, instead of quietly becoming an empty game
and throwing away a game in progress.
"""

import os

import engine

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game.txt")


def loads(text):
    """Parse a move sequence. Raises ValueError on anything else."""
    line = (text or "").strip()
    if not line:
        return []
    if not line.isdigit():
        raise ValueError("the game file should hold digits only, found %r" % line)
    columns = [int(ch) for ch in line]
    for col in columns:
        if not 0 <= col < engine.WIDTH:
            raise ValueError("column %d is off the board" % col)
    engine.replay(columns)  # raises if the sequence breaks the rules
    return columns


def dumps(columns):
    return "".join(str(c) for c in columns) + "\n"


def read(path=None):
    path = path or PATH
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as fh:
        return loads(fh.read())


def write(columns, path=None):
    path = path or PATH
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(dumps(columns))
