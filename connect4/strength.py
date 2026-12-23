"""Score the bot against the frozen benchmark, head to head.

Run it: python3 strength.py [games]

Each pairing is played twice from the same random opening, once with each bot
moving first, so an opening that happens to favour whoever starts cannot
flatter either of them. A draw counts half a point, as it does in chess.

The number this prints is the only evidence that a change made the bot
stronger. A change that does not move it is not an improvement, whatever it
looks like in the diff.
"""

import random
import sys
import time

import baseline
import bot
import engine


def _opening(rng, plies):
    """A short random opening that both bots then inherit."""
    while True:
        seq, pos = [], engine.replay([])
        for _ in range(plies):
            seq.append(rng.choice(pos.playable_columns()))
            pos = engine.replay(seq)
            if pos.is_over():
                break
        if not pos.is_over():
            return seq


def run(pairs=24, plies=4, seed=2026):
    rng = random.Random(seed)
    score = {"bot": 0.0, "baseline": 0.0}
    draws = 0
    t0 = time.time()

    for pair in range(pairs):
        opening = _opening(rng, plies)
        for challenger_first in (True, False):
            seq = list(opening)
            pos = engine.replay(seq)
            # Who is to move from the opening, and which engine that is.
            turn = len(seq) % 2  # 0 means red to move
            if challenger_first:
                engines = {turn: bot, 1 - turn: baseline}
            else:
                engines = {turn: baseline, 1 - turn: bot}
            while not pos.is_over():
                mover = engines[len(seq) % 2]
                col = mover.choose_move(seq)
                if col not in pos.playable_columns():
                    raise AssertionError(
                        "%s played illegal column %s from %s"
                        % (mover.__name__, col, seq)
                    )
                seq.append(col)
                pos = engine.replay(seq)

            result = engine.outcome(seq)
            if result == "draw":
                score["bot"] += 0.5
                score["baseline"] += 0.5
                draws += 1
                continue
            # The side that just moved won; its index is (len(seq) - 1) % 2.
            winner = engines[(len(seq) - 1) % 2]
            score["bot" if winner is bot else "baseline"] += 1.0

    games = pairs * 2
    elapsed = time.time() - t0
    print("%d games, %d openings, both sides of each, in %.0fs" % (games, pairs, elapsed))
    print("  bot      %5.1f" % score["bot"])
    print("  baseline %5.1f" % score["baseline"])
    print("  draws    %5d" % draws)
    print("  bot score: %.1f%%" % (100.0 * score["bot"] / games))
    return score["bot"] / games


if __name__ == "__main__":
    pairs = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    run(pairs=pairs)
