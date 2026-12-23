"""The opponent: negamax with alpha-beta, depth-limited.

A full Connect Four solver is a solved problem but an expensive one, and this
runs inside a GitHub Actions job that someone is waiting on. So the search is
depth-limited with a positional evaluation, which is strong enough to punish a
careless move and fast enough to answer in a second or two.

Three things are guaranteed rather than hoped for, and the harness in
test_connect4.py holds them: the move is always legal, an immediate win is
always taken, and an immediate loss is always blocked. Those are checked
before the search runs, so no amount of search weirdness can lose them.
"""

import engine

DEPTH = 8

# Searching the middle first makes alpha-beta cut far more branches, because
# central columns take part in more possible lines than the edges.
ORDER = (3, 2, 4, 1, 5, 0, 6)

# How much a square is worth, by how many four-in-a-row lines pass through it.
# The centre column is on seven such lines, the outer columns on three.
COLUMN_VALUE = (3, 4, 5, 7, 5, 4, 3)

WIN = 10_000


def _evaluate(pos):
    """Score a non-terminal position for the side to move.

    Deliberately simple: stones nearer the middle are worth more, and a stone
    is counted for whoever owns it. A cleverer evaluation would weigh open
    threes, but the search already finds those within its horizon, and a
    heuristic that disagrees with the search costs more than it buys.
    """
    score = 0
    mine = pos.current
    theirs = pos.current ^ pos.mask
    for col in range(engine.WIDTH):
        mask = engine.column_mask(col)
        value = COLUMN_VALUE[col]
        score += value * bin(mine & mask).count("1")
        score -= value * bin(theirs & mask).count("1")
    return score


def _negamax(pos, depth, alpha, beta):
    # A win is checked by the caller before recursing, so reaching here with
    # the opponent already won would be a bug rather than a position.
    if pos.is_full():
        return 0
    if depth == 0:
        return _evaluate(pos)

    best = -WIN * 10
    for col in ORDER:
        if not pos.can_play(col):
            continue
        if pos.is_winning_move(col):
            # Prefer a win that arrives sooner, so the bot finishes a game off
            # instead of shuffling while it is winning.
            return WIN + depth
        child = pos.copy()
        child.play(col)
        score = -_negamax(child, depth - 1, -beta, -alpha)
        if score > best:
            best = score
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def choose_move(columns, depth=DEPTH):
    """The column the bot plays. Raises ValueError if the game is over."""
    pos = engine.replay(columns)
    if pos.is_over():
        raise ValueError("the game has already finished")

    playable = pos.playable_columns()

    # 1. Win now if it is there to be taken.
    for col in ORDER:
        if col in playable and pos.is_winning_move(col):
            return col

    # 2. Block an immediate loss. Asked by playing the opponent's stone in
    #    each square and seeing whether that would have won for them.
    for col in ORDER:
        if col not in playable:
            continue
        after = pos.copy()
        after.play(col)
        # `after` is the opponent to move; a win for them in the same column
        # would mean we had to take that square ourselves.
        threat = pos.copy()
        threat.current ^= threat.mask  # look through the opponent's eyes
        if threat.is_winning_move(col):
            return col

    # 3. Otherwise, search.
    best_col, best_score = playable[0], -WIN * 10
    for col in ORDER:
        if col not in playable:
            continue
        child = pos.copy()
        child.play(col)
        if child.opponent_won():
            return col
        # Do not hand the opponent a win on their reply.
        score = -_negamax(child, depth - 1, -WIN * 10, WIN * 10)
        if score > best_score:
            best_col, best_score = col, score
    return best_col
