"""Puzzles for the back page: a sudoku and a word search built from today's headlines."""
import random
import re

# ---------- sudoku ----------

def _valid(g, r, c, n):
    if n in g[r]:
        return False
    if any(g[i][c] == n for i in range(9)):
        return False
    br, bc = 3 * (r // 3), 3 * (c // 3)
    return all(g[i][j] != n for i in range(br, br + 3) for j in range(bc, bc + 3))


def _fill(g, rng):
    for r in range(9):
        for c in range(9):
            if g[r][c] == 0:
                nums = list(range(1, 10))
                rng.shuffle(nums)
                for n in nums:
                    if _valid(g, r, c, n):
                        g[r][c] = n
                        if _fill(g, rng):
                            return True
                        g[r][c] = 0
                return False
    return True


def _count(g, limit=2):
    for r in range(9):
        for c in range(9):
            if g[r][c] == 0:
                total = 0
                for n in range(1, 10):
                    if _valid(g, r, c, n):
                        g[r][c] = n
                        total += _count(g, limit - total)
                        g[r][c] = 0
                        if total >= limit:
                            return total
                return total
    return 1


def sudoku(seed, clues=30):
    """Returns (puzzle, solution) as 9x9 lists; 0 = blank. Always has exactly one solution."""
    rng = random.Random(seed)
    sol = [[0] * 9 for _ in range(9)]
    _fill(sol, rng)
    puz = [row[:] for row in sol]
    cells = [(r, c) for r in range(9) for c in range(9)]
    rng.shuffle(cells)
    filled = 81
    for r, c in cells:
        if filled <= clues:
            break
        keep = puz[r][c]
        puz[r][c] = 0
        if _count([row[:] for row in puz]) != 1:
            puz[r][c] = keep
        else:
            filled -= 1
    return puz, sol


# ---------- word search ----------

STOP = set("""about above after again against along among around because before being below between
both could during every first from have having here into itself just like many might more most much
must never other over said same should since some still such than that their them then there these
they this those through under until very were what when where which while will with within without
would your says says year years news today week amid after over says""".split())

DIRS = [(0, 1), (1, 0), (1, 1), (-1, 1), (0, -1), (-1, 0), (-1, -1), (1, -1)]


def headline_words(headlines, n=10, min_len=5, max_len=10):
    seen, words = set(), []
    for h in headlines:
        for w in re.findall(r"[A-Za-z]+", h):
            u = w.upper()
            if min_len <= len(u) <= max_len and w.lower() not in STOP and u not in seen:
                seen.add(u)
                words.append(u)
    return words[: n * 2]


def word_search(words, seed, size=13, want=10):
    rng = random.Random(seed)
    grid = [[""] * size for _ in range(size)]
    placed = []
    for w in sorted(words, key=len, reverse=True):
        if len(placed) >= want:
            break
        for _ in range(200):
            dr, dc = rng.choice(DIRS)
            r, c = rng.randrange(size), rng.randrange(size)
            er, ec = r + dr * (len(w) - 1), c + dc * (len(w) - 1)
            if not (0 <= er < size and 0 <= ec < size):
                continue
            path = [(r + dr * i, c + dc * i) for i in range(len(w))]
            if all(grid[y][x] in ("", w[i]) for i, (y, x) in enumerate(path)):
                for i, (y, x) in enumerate(path):
                    grid[y][x] = w[i]
                placed.append((w, path))
                break
    answer_cells = {cell for _, path in placed for cell in path}
    letters = "ABCDEFGHIJKLMNOPRSTUW"
    puzzle = [[grid[r][c] or rng.choice(letters) for c in range(size)] for r in range(size)]
    key = [[puzzle[r][c] if (r, c) in answer_cells else "·" for c in range(size)] for r in range(size)]
    return puzzle, key, sorted(w for w, _ in placed)
