"""The harness, written before the bot it measures.

Three properties matter, because a bot on a public profile that gets any of
them wrong is worse than no bot at all:

  1. It never plays an illegal move.
  2. It takes a win that is available this turn.
  3. It blocks a loss that would otherwise arrive next turn.

Everything else is strength, which is a preference. These three are
correctness. Run with: python3 -m unittest discover -s connect4
"""

import random
import types
import unittest

import baseline
import engine
import state
from bot import choose_move
from render import board_block, status_line


def board(rows):
    """Build the move sequence that reaches the pictured board.

    `rows` is written top row first, as the board is drawn, with '.' for an
    empty square, 'R' for red and 'Y' for yellow. Red moves first.

    The sequence is scheduled rather than assembled: at each turn it looks for
    a column whose next missing stone is the colour now to move. That respects
    the order of stones within a column, which simply collecting the reds and
    the yellows does not. A picture no real game could reach raises here,
    which is the point: a test board that quietly becomes a different board is
    worse than one that fails.
    """
    grid = [list(r.replace(" ", "")) for r in rows]
    grid.reverse()  # bottom row first
    stacks = []
    for col in range(engine.WIDTH):
        stack = []
        for row in range(engine.HEIGHT):
            ch = grid[row][col]
            if ch == ".":
                # Nothing may float above a gap.
                for above in range(row + 1, engine.HEIGHT):
                    if grid[above][col] != ".":
                        raise AssertionError(
                            "column %d has a stone floating above a gap" % col
                        )
                break
            stack.append(ch)
        stacks.append(stack)

    filled = [0] * engine.WIDTH
    remaining = sum(len(s) for s in stacks)
    turn = "R"
    seq = []
    while remaining:
        for col in range(engine.WIDTH):
            if filled[col] < len(stacks[col]) and stacks[col][filled[col]] == turn:
                seq.append(col)
                filled[col] += 1
                remaining -= 1
                turn = "Y" if turn == "R" else "R"
                break
        else:
            raise AssertionError("no real game reaches this board:\n" + "\n".join(rows))
    # Reject a picture that could only be reached through a finished game.
    engine.replay(seq)
    return seq


class TestBoardHelper(unittest.TestCase):
    """The helper is test equipment, so it is itself tested."""

    def test_it_reproduces_the_picture(self):
        rows = [
            ". . . . . . .",
            ". . . . . . .",
            ". . . . . . .",
            "R . . . . . .",
            "R . . . . . .",
            "R . Y . Y . Y",
        ]
        self.assertEqual(engine.cells(board(rows)), [
            [None] * 7,
            [None] * 7,
            [None] * 7,
            ["red"] + [None] * 6,
            ["red"] + [None] * 6,
            ["red", None, "yellow", None, "yellow", None, "yellow"],
        ])

    def test_it_refuses_a_floating_stone(self):
        with self.assertRaises(AssertionError):
            board(
                [
                    ". . . . . . .",
                    ". . . . . . .",
                    ". . . . . . .",
                    ". . . . . . .",
                    "R . . . . . .",
                    ". . . . . . .",
                ]
            )

    def test_it_refuses_an_unreachable_colour_count(self):
        with self.assertRaises(AssertionError):
            board(
                [
                    ". . . . . . .",
                    ". . . . . . .",
                    ". . . . . . .",
                    ". . . . . . .",
                    ". . . . . . .",
                    "R R R R R R R",
                ]
            )


class TestEngine(unittest.TestCase):
    def test_empty_board_has_seven_moves(self):
        pos = engine.replay([])
        self.assertEqual(pos.playable_columns(), list(range(7)))

    def test_a_column_fills_after_six_stones(self):
        pos = engine.replay([3, 3, 3, 3, 3, 3])
        self.assertFalse(pos.can_play(3))
        self.assertEqual(pos.playable_columns(), [0, 1, 2, 4, 5, 6])

    def test_vertical_win_is_detected(self):
        self.assertEqual(engine.outcome([0, 1, 0, 1, 0, 1, 0]), "red")

    def test_horizontal_win_is_detected(self):
        self.assertEqual(engine.outcome([0, 0, 1, 1, 2, 2, 3]), "red")

    def test_yellow_can_win_too(self):
        self.assertEqual(engine.outcome([0, 1, 0, 1, 0, 1, 2, 1]), "yellow")

    def test_diagonal_win_is_detected(self):
        # Red climbs (0,0) (1,1) (2,2) (3,3) while yellow fills underneath.
        # Spelled as moves rather than as a picture, because the stacking
        # order is the whole point of a diagonal.
        seq = [0, 1, 1, 2, 6, 2, 2, 3, 6, 3, 6, 3, 3]
        self.assertEqual(engine.outcome(seq), "red")

    def test_game_in_progress_has_no_outcome(self):
        self.assertIsNone(engine.outcome([3, 3, 4]))

    def test_a_full_board_is_always_over(self):
        """Whatever is played, forty-two stones end the game."""
        rng = random.Random(7)
        for _ in range(30):
            pos = engine.replay([])
            while not pos.is_over():
                pos.play(rng.choice(pos.playable_columns()))
            self.assertTrue(pos.opponent_won() or pos.moves == 42)

    def test_replay_rejects_an_overfull_column(self):
        with self.assertRaises(ValueError):
            engine.replay([3, 3, 3, 3, 3, 3, 3])

    def test_replay_rejects_a_column_off_the_board(self):
        with self.assertRaises(ValueError):
            engine.replay([9])

    def test_replay_rejects_moves_after_the_game_ended(self):
        with self.assertRaises(ValueError):
            engine.replay([0, 1, 0, 1, 0, 1, 0, 2])

    def test_side_to_move_alternates_from_red(self):
        self.assertEqual(engine.side_to_move([]), "red")
        self.assertEqual(engine.side_to_move([3]), "yellow")
        self.assertEqual(engine.side_to_move([3, 3]), "red")

    def test_cells_places_stones_bottom_up(self):
        grid = engine.cells([3, 3])
        self.assertEqual(grid[5][3], "red")  # bottom row
        self.assertEqual(grid[4][3], "yellow")
        self.assertIsNone(grid[3][3])

    def test_winning_cells_names_the_four_squares(self):
        self.assertEqual(len(engine.winning_cells([0, 1, 0, 1, 0, 1, 0])), 4)

    def test_winning_cells_is_empty_mid_game(self):
        self.assertEqual(engine.winning_cells([3, 3, 4]), set())


class TestBotIsLegal(unittest.TestCase):
    def test_bot_only_ever_names_a_playable_column(self):
        """Play 60 games out against random play, checking every bot reply."""
        rng = random.Random(11)
        for game in range(60):
            seq = []
            pos = engine.replay(seq)
            while not pos.is_over():
                col = choose_move(seq, depth=4)
                self.assertIn(
                    col,
                    pos.playable_columns(),
                    "game %d: bot chose column %s from %s" % (game, col, seq),
                )
                seq.append(col)
                pos = engine.replay(seq)
                if pos.is_over():
                    break
                seq.append(rng.choice(pos.playable_columns()))
                pos = engine.replay(seq)

    def test_bot_refuses_a_finished_game(self):
        with self.assertRaises(ValueError):
            choose_move([0, 1, 0, 1, 0, 1, 0])


class TestBotTakesTheWin(unittest.TestCase):
    def assert_plays(self, rows, column):
        seq = board(rows)
        self.assertEqual(engine.side_to_move(seq), "red", "red should be to move")
        self.assertEqual(
            choose_move(seq),
            column,
            "expected column %s on\n%s" % (column, "\n".join(rows)),
        )

    def test_takes_a_vertical_win(self):
        self.assert_plays(
            [
                ". . . . . . .",
                ". . . . . . .",
                ". . . . . . .",
                "R . . . . . .",
                "R . . . . . .",
                "R . Y . Y . Y",
            ],
            0,
        )

    def test_takes_a_horizontal_win(self):
        self.assert_plays(
            [
                ". . . . . . .",
                ". . . . . . .",
                ". . . . . . .",
                ". . . . . . .",
                "Y Y . . . . .",
                "R R R . . Y .",
            ],
            3,
        )

    def test_prefers_its_own_win_over_blocking(self):
        """Both sides are one move from winning. Winning beats blocking."""
        self.assert_plays(
            [
                ". . . . . . .",
                ". . . . . . .",
                ". . . . . . .",
                "R . . . . . .",
                "R . . . . . .",
                "R . . . Y Y Y",
            ],
            0,
        )


class TestBotBlocks(unittest.TestCase):
    def test_blocks_a_vertical_threat(self):
        seq = board(
            [
                ". . . . . . .",
                ". . . . . . .",
                ". . . . . . .",
                ". . Y . . . .",
                ". . Y . . . .",
                "R . Y . R . R",
            ]
        )
        self.assertEqual(engine.side_to_move(seq), "red")
        self.assertEqual(choose_move(seq), 2)

    def test_blocks_a_horizontal_threat(self):
        seq = board(
            [
                ". . . . . . .",
                ". . . . . . .",
                ". . . . . . .",
                ". . . . . . .",
                ". R R . . . .",
                "R Y Y Y . . .",
            ]
        )
        # Counting from zero, yellow's three sits on the bottom row at columns
        # 1, 2 and 3. Column 0 is already red, so the only square that
        # completes the line is column 4.
        self.assertEqual(engine.side_to_move(seq), "red")
        self.assertEqual(choose_move(seq), 4)


class TestState(unittest.TestCase):
    def test_a_move_sequence_round_trips(self):
        self.assertEqual(state.loads(state.dumps([3, 3, 4])), [3, 3, 4])

    def test_an_empty_file_is_an_empty_game(self):
        self.assertEqual(state.loads(""), [])
        self.assertEqual(state.loads("\n\n"), [])

    def test_rubbish_in_the_file_is_rejected_not_guessed(self):
        for bad in ("12x", "9", "3,4", "-1"):
            with self.assertRaises(ValueError, msg=bad):
                state.loads(bad)

    def test_a_sequence_that_breaks_the_rules_is_rejected(self):
        with self.assertRaises(ValueError):
            state.loads("3333333")


class TestRender(unittest.TestCase):
    def test_the_board_block_never_contains_a_brace(self):
        """main.py runs str.format() over the whole README.

        A literal brace anywhere in the file crashes the chess bot on the next
        move anyone plays, so this renderer must never emit one.
        """
        for seq in ([], [3], [3, 3, 4, 4], [0, 1, 0, 1, 0, 1, 0]):
            block = board_block(seq, "pablowilliams", "pablowilliams")
            self.assertNotIn(chr(123), block)
            self.assertNotIn(chr(125), block)

    def test_a_live_board_offers_a_link_for_every_playable_column(self):
        block = board_block([], "pablowilliams", "pablowilliams")
        self.assertEqual(block.count("issues/new?"), engine.WIDTH)

    def test_a_finished_board_offers_no_column_links(self):
        """A link on a finished game would promise a move the workflow refuses."""
        block = board_block([0, 1, 0, 1, 0, 1, 0], "pablowilliams", "pablowilliams")
        self.assertNotIn("Column", block)

    def test_a_full_column_is_not_linked(self):
        block = board_block([3, 3, 3, 3, 3, 3], "pablowilliams", "pablowilliams")
        self.assertEqual(block.count("issues/new?"), engine.WIDTH - 1)

    def test_the_winning_four_are_marked(self):
        block = board_block([0, 1, 0, 1, 0, 1, 0], "pablowilliams", "pablowilliams")
        self.assertEqual(block.count("\U0001f7e5"), 4)

    def test_status_names_the_winner(self):
        self.assertIn("Yellow", status_line([0, 1, 0, 1, 0, 1, 2, 1]))
        self.assertIn("Red", status_line([0, 1, 0, 1, 0, 1, 0]))

    def test_status_invites_a_move_while_the_game_runs(self):
        self.assertIn("your move", status_line([3, 3]).lower())


class TestThreatPrimitives(unittest.TestCase):
    """engine.winning_squares is the whole evaluation, so it is checked against
    a brute-force reference rather than trusted. A subtle shift error there
    would quietly weaken the bot instead of crashing it."""

    @staticmethod
    def reference(position, mask):
        out = 0
        for col in range(engine.WIDTH):
            for row in range(engine.HEIGHT):
                bit = 1 << (col * 7 + row)
                if mask & bit:
                    continue
                if engine.is_alignment(position | bit):
                    out |= bit
        return out

    def test_matches_brute_force_on_many_positions(self):
        rng = random.Random(1)
        checked = 0
        for _ in range(400):
            pos = engine.replay([])
            seq = []
            for _ in range(rng.randint(0, 30)):
                if pos.is_over():
                    break
                col = rng.choice(pos.playable_columns())
                seq.append(col)
                pos = engine.replay(seq)
            mine, theirs = pos.current, pos.current ^ pos.mask
            if engine.is_alignment(mine) or engine.is_alignment(theirs):
                # A decided game: the reference marks every empty square,
                # because the four is already on the board.
                continue
            for who in (mine, theirs):
                checked += 1
                self.assertEqual(
                    engine.winning_squares(who, pos.mask),
                    self.reference(who, pos.mask),
                )
        self.assertGreater(checked, 200, "too few positions actually compared")

    def test_possible_agrees_with_playable_columns(self):
        for seq in ([], [3], [3, 3, 3, 3, 3, 3], [0, 1, 2, 3, 4, 5, 6]):
            pos = engine.replay(seq)
            expected = 0
            for col in pos.playable_columns():
                height = sum(1 for c in seq if c == col)
                expected |= 1 << (col * 7 + height)
            self.assertEqual(engine.possible(pos.mask), expected)

    def test_no_winning_square_on_an_empty_board(self):
        self.assertEqual(engine.winning_squares(0, 0), 0)


class TestBotAvoidsBlunders(unittest.TestCase):
    def test_it_never_hands_the_opponent_an_immediate_win(self):
        """Playing beneath a square the opponent wins on loses on the spot.

        Rather than draw one board, this hunts for real positions where the
        trap exists: the side to move has no win of its own, is under no
        immediate threat, and yet at least one legal move would give the
        opponent a win next turn. The bot must avoid every such move.
        """
        rng = random.Random(17)
        tested = 0
        for _ in range(3000):
            if tested >= 25:
                break
            pos = engine.replay([])
            seq = []
            for _ in range(rng.randint(6, 24)):
                if pos.is_over():
                    break
                col = rng.choice(pos.playable_columns())
                seq.append(col)
                pos = engine.replay(seq)
            if pos.is_over():
                continue
            # No win available to us, and nothing to block right now.
            if any(pos.is_winning_move(c) for c in pos.playable_columns()):
                continue
            mirror = pos.copy()
            mirror.current ^= mirror.mask
            if any(mirror.is_winning_move(c) for c in pos.playable_columns()):
                continue
            # Which of our moves would hand the opponent a win?
            losing = []
            for col in pos.playable_columns():
                after = engine.replay(seq + [col])
                if any(after.is_winning_move(d) for d in after.playable_columns()):
                    losing.append(col)
            if not losing or len(losing) == len(pos.playable_columns()):
                continue  # nothing to avoid, or nothing safe to pick
            tested += 1
            chosen = choose_move(seq, depth=6)
            self.assertNotIn(
                chosen,
                losing,
                "bot played %s from %s, handing the opponent a win" % (chosen, seq),
            )
        self.assertGreaterEqual(tested, 10, "too few trap positions found to be meaningful")

    def test_it_answers_within_its_budget(self):
        """The move runs inside a job someone is waiting on."""
        import time as _time

        start = _time.monotonic()
        choose_move([3, 3, 2, 4, 1, 0], budget=0.5)
        self.assertLess(_time.monotonic() - start, 2.0)

    def test_a_fixed_depth_search_is_deterministic(self):
        """The tests and the strength harness depend on this."""
        seq = [3, 3, 2, 4]
        self.assertEqual(
            [choose_move(seq, depth=6) for _ in range(3)],
            [choose_move(seq, depth=6)] * 3,
        )


class TestStrengthDoesNotRegress(unittest.TestCase):
    """A floor under the bot's playing strength.

    strength.py is the real measurement and takes minutes; this is the cheap
    version that runs on every push, so a change that quietly makes the bot
    worse cannot reach a live game. Both engines search the same depth here,
    which compares the algorithm rather than the clock.
    """

    def test_it_beats_the_frozen_bot_at_equal_depth(self):
        import strength

        fixed_new = types.ModuleType("new")
        fixed_new.choose_move = lambda seq, depth=6: choose_move(seq, depth=6)
        fixed_old = types.ModuleType("old")
        fixed_old.choose_move = lambda seq, depth=6: baseline.choose_move(seq, depth=6)

        saved = strength.bot, strength.baseline
        strength.bot, strength.baseline = fixed_new, fixed_old
        try:
            score = strength.run(pairs=5, plies=6)
        finally:
            strength.bot, strength.baseline = saved
        self.assertGreaterEqual(
            score, 0.6, "the bot no longer clearly beats the frozen benchmark"
        )


if __name__ == "__main__":
    unittest.main()
