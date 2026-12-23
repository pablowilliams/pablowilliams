"""Connect Four rules, as bitboards. Standard library only.

The whole game is stored as the sequence of columns played, nothing else.
Everything else here is derived from that sequence, so the file on disk cannot
drift out of step with the board drawn in the README: there is only one fact,
and both of them read it.

Board layout, following the usual Connect Four bitboard trick: seven columns of
seven bits each, of which only the bottom six are playable. The seventh bit is
a sentinel that keeps a column's stones from running into the next column's
during the shift tests in `is_alignment`.

    bit index = column * 7 + row,  row 0 at the bottom
"""

WIDTH = 7
HEIGHT = 6

# One bit per column, at the bottom row.
BOTTOM = sum(1 << (col * 7) for col in range(WIDTH))
# Every playable square.
BOARD = BOTTOM * ((1 << HEIGHT) - 1)


def bottom_mask(col):
    return 1 << (col * 7)


def top_mask(col):
    """The highest playable square of a column."""
    return 1 << (col * 7 + HEIGHT - 1)


def column_mask(col):
    return ((1 << HEIGHT) - 1) << (col * 7)


def is_alignment(position):
    """True when `position` holds four in a row, in any direction.

    Four parallel shift tests, one per direction. Shifting by the column
    stride (7) walks sideways, by 6 and 8 walks the two diagonals, by 1 walks
    up. The second test of each pair doubles the distance, so a surviving bit
    had four stones behind it.
    """
    # Horizontal.
    m = position & (position >> 7)
    if m & (m >> 14):
        return True
    # Diagonal, bottom-left to top-right.
    m = position & (position >> 6)
    if m & (m >> 12):
        return True
    # Diagonal, top-left to bottom-right.
    m = position & (position >> 8)
    if m & (m >> 16):
        return True
    # Vertical.
    m = position & (position >> 1)
    if m & (m >> 2):
        return True
    return False


class Position:
    """A position, from the point of view of the player to move.

    `current` holds the stones of the player whose turn it is, `mask` holds
    every stone on the board. Playing a move flips the point of view, so
    `current` is always the side about to play. Keeping it this way means the
    win test never has to ask whose stones it is looking at.
    """

    __slots__ = ("current", "mask", "moves")

    def __init__(self, current=0, mask=0, moves=0):
        self.current = current
        self.mask = mask
        self.moves = moves

    def copy(self):
        return Position(self.current, self.mask, self.moves)

    def can_play(self, col):
        return 0 <= col < WIDTH and (self.mask & top_mask(col)) == 0

    def playable_columns(self):
        return [c for c in range(WIDTH) if self.can_play(c)]

    def play(self, col):
        """Drop a stone in `col`. The point of view flips to the opponent."""
        self.current ^= self.mask
        self.mask |= self.mask + bottom_mask(col)
        self.moves += 1

    def is_winning_move(self, col):
        """Would playing `col` win immediately, for the player to move?"""
        if not self.can_play(col):
            return False
        landing = (self.mask + bottom_mask(col)) & column_mask(col)
        return is_alignment(self.current | landing)

    def opponent_won(self):
        """True when the side that has just moved has four in a row.

        `current` is the side to move, so the opponent's stones are everything
        else on the board.
        """
        return is_alignment(self.current ^ self.mask)

    def is_full(self):
        return self.mask == BOARD

    def is_over(self):
        return self.opponent_won() or self.is_full()


def replay(columns):
    """Build a position from a sequence of columns, rejecting a bad sequence.

    This is the seam. A move sequence arrives from a file in the repository
    that any workflow run may have written, so it is checked here, once,
    rather than trusted and allowed to produce a nonsense board later.
    """
    pos = Position()
    for i, col in enumerate(columns):
        if not isinstance(col, int):
            raise ValueError("move %d is not a column number" % (i + 1))
        if not pos.can_play(col):
            raise ValueError("move %d (column %s) cannot be played" % (i + 1, col))
        if pos.is_over():
            raise ValueError("move %d comes after the game has ended" % (i + 1))
        pos.play(col)
    return pos


def cells(columns):
    """Who owns each square, as rows from the top down.

    Returns a list of `HEIGHT` lists of `WIDTH` entries, each "red", "yellow"
    or None. Red always moves first, so a stone's colour follows the parity of
    the move that placed it.
    """
    grid = [[None] * WIDTH for _ in range(HEIGHT)]
    heights = [0] * WIDTH
    for i, col in enumerate(columns):
        row = heights[col]
        heights[col] += 1
        grid[row][col] = "red" if i % 2 == 0 else "yellow"
    # Row 0 is the bottom of the board but the first row printed is the top.
    grid.reverse()
    return grid


def winning_cells(columns):
    """The four squares that won the game, or an empty set if nobody has won.

    Found by walking the grid rather than by bit tricks: the renderer needs
    the coordinates, not a yes or no, and this runs once per move.
    """
    grid = cells(columns)
    runs = []
    for r in range(HEIGHT):
        for c in range(WIDTH):
            who = grid[r][c]
            if who is None:
                continue
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                line = []
                for step in range(4):
                    rr, cc = r + dr * step, c + dc * step
                    if not (0 <= rr < HEIGHT and 0 <= cc < WIDTH):
                        break
                    if grid[rr][cc] != who:
                        break
                    line.append((rr, cc))
                if len(line) == 4:
                    runs.append(line)
    return set(runs[0]) if runs else set()


def outcome(columns):
    """"red", "yellow", "draw", or None while the game is still running."""
    pos = replay(columns)
    if pos.opponent_won():
        # The side that just moved won. Red moved on even indices.
        return "red" if (len(columns) - 1) % 2 == 0 else "yellow"
    if pos.is_full():
        return "draw"
    return None


def side_to_move(columns):
    return "red" if len(columns) % 2 == 0 else "yellow"


def possible(mask):
    """A bitboard of the squares that can be played right now."""
    return (mask + BOTTOM) & BOARD


def winning_squares(position, mask):
    """Every empty square that would complete four for `position`.

    The four directions are tested by shifting the board against itself, the
    same trick `is_alignment` uses, but kept as a bitboard of squares rather
    than collapsed to a yes or no. The search needs the squares: a threat the
    opponent cannot answer is what decides a game of Connect Four, and
    counting them is most of the evaluation.

    Checked against a brute-force reference in the harness, because a subtle
    shift error here would quietly weaken the bot rather than crash it.
    """
    # Vertical: three stacked, with the square above them.
    r = (position << 1) & (position << 2) & (position << 3)

    # Horizontal.
    p = (position << 7) & (position << 14)
    r |= p & (position << 21)
    r |= p & (position >> 7)
    p = (position >> 7) & (position >> 14)
    r |= p & (position << 7)
    r |= p & (position >> 21)

    # Diagonal, bottom-left to top-right.
    p = (position << 6) & (position << 12)
    r |= p & (position << 18)
    r |= p & (position >> 6)
    p = (position >> 6) & (position >> 12)
    r |= p & (position << 6)
    r |= p & (position >> 18)

    # Diagonal, top-left to bottom-right.
    p = (position << 8) & (position << 16)
    r |= p & (position << 24)
    r |= p & (position >> 8)
    p = (position >> 8) & (position >> 16)
    r |= p & (position << 8)
    r |= p & (position >> 24)

    return r & BOARD & ~mask


def column_of(bit):
    """The column a single-bit square sits in."""
    return bit.bit_length() // 7 if bit else 0
