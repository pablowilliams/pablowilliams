"""The opponent: negamax with alpha-beta, a transposition table and
iterative deepening to a time budget.

Three things are guaranteed rather than searched for, because a bot on a
public profile that gets one of them wrong is worse than no bot at all: the
move is always legal, an immediate win is always taken, and an immediate loss
is always blocked. They are settled before the search runs, so no amount of
search weirdness can lose them. connect4/test_connect4.py holds them.

Everything past that is strength, and strength is a number: strength.py plays
this against the frozen December 2026 bot in baseline.py and prints a score.
A change that does not move that score is not an improvement.

What makes this stronger than the first version:

  * It counts threats instead of counting stones. A square that completes a
    four is the only thing that decides Connect Four, and the evaluation now
    reads those directly off the bitboard.
  * It will not play a square underneath an opponent's winning square, which
    is how most casual games are actually thrown away.
  * It recognises a position where every legal move loses, rather than
    stumbling into one and discovering it a ply later.
  * A transposition table means a position reached by two move orders is
    searched once, which is most of why it can now afford to look deeper.
  * It searches for a fixed time rather than a fixed depth, so it uses the
    whole budget in a quiet position and still answers promptly in a sharp
    one.
"""

import os
import time

import engine

# Searching the middle first makes alpha-beta cut far more branches, because
# central columns take part in more possible lines than the edges.
ORDER = (3, 2, 4, 1, 5, 0, 6)

# How many four-in-a-row lines pass through each column.
COLUMN_VALUE = (3, 4, 5, 7, 5, 4, 3)

WIN = 10_000
INFINITY = WIN * 10

# How long a move may take. This runs in a GitHub Actions job that somebody is
# waiting on, so the ceiling is set by their patience, not by the hardware.
#
# Twenty seconds rather than three, because the thinking is the small part of
# the wait: the job spends about seventeen seconds on checkout, Python, the
# tests and the push whatever the bot does, so quadrupling the search roughly
# doubles the wait instead of multiplying it.
#
# Do not expect much from raising it further. Each extra ply costs roughly
# twice the time of the one before, and extra plies buy less than they look
# like they should: measured over the same openings, three extra plies scored
# 53% and six scored 65%. The returns are real but they diminish fast.
#
# Override with CONNECT4_BUDGET to tune it without touching the code.
BUDGET = float(os.environ.get("CONNECT4_BUDGET", "20"))
MAX_DEPTH = 42

# The depth the last search actually finished, so the workflow log records
# what the runner managed rather than leaving it to be guessed from a
# developer's much faster laptop.
last_depth = 0

EXACT, LOWER, UPPER = 0, 1, 2


class _OutOfTime(Exception):
    """Raised to abandon a deepening pass whose result cannot be trusted."""


def _losing_squares(pos):
    """Squares that hand the opponent a win if we play directly below them."""
    opponent = pos.current ^ pos.mask
    return engine.winning_squares(opponent, pos.mask)


def _candidate_moves(pos):
    """The columns worth considering, as a list, best guess first.

    Forced replies collapse the list to one move. A move that drops a stone
    directly beneath a square the opponent would win on is dropped entirely,
    since playing it loses on the spot. If that leaves nothing, every move
    loses and the caller is told so.
    """
    playable = engine.possible(pos.mask)
    threats = _losing_squares(pos)

    forced = playable & threats
    if forced:
        if forced & (forced - 1):
            # Two separate squares win for the opponent. One can be blocked.
            return []
        playable = forced
    else:
        # Never fill in the square below one the opponent wins on.
        playable &= ~(threats >> 1)
        if not playable:
            return []

    columns = [c for c in ORDER if playable & engine.column_mask(c)]
    return columns


def _evaluate(pos):
    """Score a quiet position for the side to move, in threats.

    Threats that can be played this instant are worth far more than threats
    stacked high up the board, and the opponent's threats are weighted a
    little heavier than ours, which keeps the bot from walking into a
    counter-attack while admiring its own.
    """
    mine = pos.current
    theirs = pos.current ^ pos.mask
    playable = engine.possible(pos.mask)

    my_threats = engine.winning_squares(mine, pos.mask)
    their_threats = engine.winning_squares(theirs, pos.mask)

    score = 0
    score += 80 * (my_threats & playable).bit_count()
    score -= 100 * (their_threats & playable).bit_count()
    score += 10 * my_threats.bit_count()
    score -= 12 * their_threats.bit_count()

    for col in range(engine.WIDTH):
        mask = engine.column_mask(col)
        value = COLUMN_VALUE[col]
        score += value * (mine & mask).bit_count()
        score -= value * (theirs & mask).bit_count()
    return score


def _negamax(pos, depth, alpha, beta, table, deadline):
    if deadline is not None and time.monotonic() > deadline:
        raise _OutOfTime

    # A win for the side to move is found here rather than a ply deeper, so
    # the score carries how soon it arrives and the bot finishes games off.
    if engine.winning_squares(pos.current, pos.mask) & engine.possible(pos.mask):
        return WIN - pos.moves

    if pos.is_full():
        return 0

    moves = _candidate_moves(pos)
    if not moves:
        # Every legal move loses. Losing later is better than losing now.
        return -(WIN - pos.moves - 1)

    if depth <= 0:
        return _evaluate(pos)

    key = (pos.current, pos.mask)
    original_alpha = alpha
    entry = table.get(key)
    best_move = None
    if entry is not None:
        stored_depth, flag, value, stored_move = entry
        if stored_depth >= depth:
            if flag == EXACT:
                return value
            if flag == LOWER:
                alpha = max(alpha, value)
            elif flag == UPPER:
                beta = min(beta, value)
            if alpha >= beta:
                return value
        best_move = stored_move

    if best_move is not None and best_move in moves:
        moves.remove(best_move)
        moves.insert(0, best_move)

    best = -INFINITY
    chosen = moves[0]
    for col in moves:
        child = pos.copy()
        child.play(col)
        score = -_negamax(child, depth - 1, -beta, -alpha, table, deadline)
        if score > best:
            best, chosen = score, col
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break

    if best <= original_alpha:
        flag = UPPER
    elif best >= beta:
        flag = LOWER
    else:
        flag = EXACT
    table[key] = (depth, flag, best, chosen)
    return best


def _root(pos, depth, table, deadline):
    """One full-width pass at `depth`. Returns (column, score)."""
    moves = _candidate_moves(pos)
    if not moves:
        # Lost whatever we do; block the most immediate threat so the game at
        # least looks played rather than resigned.
        playable = [c for c in ORDER if pos.can_play(c)]
        return playable[0], -WIN

    entry = table.get((pos.current, pos.mask))
    if entry is not None and entry[3] in moves:
        moves.remove(entry[3])
        moves.insert(0, entry[3])

    alpha, best_col = -INFINITY, moves[0]
    for col in moves:
        child = pos.copy()
        child.play(col)
        score = -_negamax(child, depth - 1, -INFINITY, -alpha, table, deadline)
        if score > alpha:
            alpha, best_col = score, col
    table[(pos.current, pos.mask)] = (depth, EXACT, alpha, best_col)
    return best_col, alpha


def choose_move(columns, depth=None, budget=BUDGET):
    """The column the bot plays. Raises ValueError if the game is over.

    With `depth`, searches exactly that deep and is deterministic, which is
    what the tests and the strength harness use. Without it, deepens until the
    budget runs out, which is what a player meets.
    """
    pos = engine.replay(columns)
    if pos.is_over():
        raise ValueError("the game has already finished")

    playable = pos.playable_columns()

    # 1. Win now if it is there to be taken.
    wins = engine.winning_squares(pos.current, pos.mask) & engine.possible(pos.mask)
    if wins:
        for col in ORDER:
            if col in playable and wins & engine.column_mask(col):
                return col

    # 2. Block an immediate loss.
    threats = _losing_squares(pos) & engine.possible(pos.mask)
    if threats:
        for col in ORDER:
            if col in playable and threats & engine.column_mask(col):
                return col

    table = {}

    if depth is not None:
        return _root(pos, depth, table, None)[0]

    global last_depth
    deadline = time.monotonic() + budget
    best = _candidate_moves(pos)
    best_col = best[0] if best else playable[0]
    last_depth = 0
    for d in range(2, MAX_DEPTH + 1):
        try:
            col, score = _root(pos, d, table, deadline)
        except _OutOfTime:
            break
        best_col = col
        last_depth = d
        if abs(score) >= WIN - 64:
            # The game is decided inside the horizon; deeper changes nothing.
            break
        if time.monotonic() > deadline:
            break
    return best_col
