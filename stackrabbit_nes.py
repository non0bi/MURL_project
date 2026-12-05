import argparse
import os
import random
import re
import subprocess
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_STACKRABBIT = os.path.join(HERE, "StackRabbit")
DEFAULT_CLI = os.path.join(HERE, "rabbit_cli.exe" if os.name == "nt" else "rabbit_cli")

RAM_X, RAM_Y, RAM_PIECE = 0x0040, 0x0041, 0x0042
RAM_LEVEL, RAM_FALLTIMER = 0x0044, 0x0045
RAM_PLAYSTATE = 0x0048
RAM_LINES, RAM_SCORE = 0x0050, 0x0053
RAM_CURTAIN = 0x0058
P1_OFFSET = 0x20
RAM_NEXT = 0x00BF
BOARD_START, BOARD_END = 0x0400, 0x04C8
EMPTY_TILE = 0xEF
PLAYSTATE_ACTIVE, PLAYSTATE_GAMEOVER = 1, 10

DOWN = 0b00100000

PIECES = "IOLJTSZ"
PIECE_INDEX = {c: i for i, c in enumerate(PIECES)}
SPAWN_ID = {"T": 2, "J": 7, "Z": 8, "O": 10, "S": 11, "L": 14, "I": 18}

NES_ID_TO_PIECE = {**{i: "T" for i in range(0, 4)}, **{i: "J" for i in range(4, 8)},
                   8: "Z", 9: "Z", 10: "O", 11: "S", 12: "S",
                   **{i: "L" for i in range(13, 17)}, 17: "I", 18: "I"}

NES_OFFSETS = [
    [(-1, 0), (0, 0), (1, 0), (0, -1)], [(0, -1), (0, 0), (1, 0), (0, 1)],
    [(-1, 0), (0, 0), (1, 0), (0, 1)], [(0, -1), (-1, 0), (0, 0), (0, 1)],
    [(0, -1), (0, 0), (-1, 1), (0, 1)], [(-1, -1), (-1, 0), (0, 0), (1, 0)],
    [(0, -1), (1, -1), (0, 0), (0, 1)], [(-1, 0), (0, 0), (1, 0), (1, 1)],
    [(-1, 0), (0, 0), (0, 1), (1, 1)], [(1, -1), (0, 0), (1, 0), (0, 1)],
    [(-1, 0), (0, 0), (-1, 1), (0, 1)], [(0, 0), (1, 0), (-1, 1), (0, 1)],
    [(0, -1), (0, 0), (1, 0), (1, 1)], [(0, -1), (0, 0), (0, 1), (1, 1)],
    [(-1, 0), (0, 0), (1, 0), (-1, 1)], [(-1, -1), (0, -1), (0, 0), (0, 1)],
    [(1, -1), (-1, 0), (0, 0), (1, 0)], [(0, -2), (0, -1), (0, 0), (0, 1)],
    [(-2, 0), (-1, 0), (0, 0), (1, 0)],
]


SEQUENCE_KINDS = ("nes", "uniform", "bag", "rom")


class PieceSequence:
    def __init__(self, kind, seed=0, pieces=None):
        self.kind, self.seed = kind, seed
        self._rng = random.Random(seed)
        self._pieces = list(pieces or [])
        self._finite = kind == "file"

    @classmethod
    def from_file(cls, path):
        text = "".join(line.split("#", 1)[0] for line in open(path))
        letters = [c for c in text.upper() if not c.isspace() and c != ","]
        bad = set(letters) - set(PIECES)
        if bad:
            raise ValueError(f"{path}: unknown piece letters {sorted(bad)} (expected {PIECES})")
        return cls("file", pieces=letters)

    def _extend(self):
        rng = self._rng
        if self.kind == "uniform":
            self._pieces.append(rng.choice(PIECES))
        elif self.kind == "bag":
            bag = list(PIECES)
            rng.shuffle(bag)
            self._pieces.extend(bag)
        elif self.kind == "nes":
            order = "TJZOSLI"
            prev = self._pieces[-1] if self._pieces else None
            r = rng.randrange(8)
            if r == 7 or order[r] == prev:
                r = rng.randrange(7)
            self._pieces.append(order[r])
        else:
            raise ValueError(self.kind)

    def __getitem__(self, i):
        while i >= len(self._pieces):
            if self._finite:
                return None
            self._extend()
        return self._pieces[i]

    def window(self, start, n):
        out = [self[i] for i in range(start, start + n)]
        return [p for p in out if p is not None]

    def prefix(self, n):
        return "".join(self.window(0, n))


def make_sequence(kind, seed=0, path=None):
    if path:
        return PieceSequence.from_file(path)
    if kind == "rom":
        return None
    return PieceSequence(kind, seed)


def load_stackrabbit_shapes(stackrabbit_dir):
    path = os.path.join(stackrabbit_dir, "src", "cpp_modules", "data", "tetrominoes.hpp")
    src = open(path).read()
    shapes = {}
    for m in re.finditer(r"const Piece PIECE_(\w) = \{ '\w', \d, \{(.*?)\},\{.*?(-?\d+) \};", src, re.S):
        letter, rows_block, initial_y = m.group(1), m.group(2), int(m.group(3))
        rots = []
        for row in re.findall(r"\{([^{}]*)\}", rows_block):
            vals = [v.strip() for v in row.split(",")]
            if "NONE" in vals:
                continue
            rots.append([int(v) for v in vals])
        shapes[letter] = (rots, initial_y)
    assert len(shapes) == 7, f"could not parse {path}: {sorted(shapes)}"
    return shapes


def placement_cells(shapes, letter, rot, x_off, y_off):
    rots, initial_y = shapes[letter]
    x, y = 3 + x_off, initial_y + y_off
    cells = set()
    for r, mask in enumerate(rots[rot]):
        shifted = mask >> x if x >= 0 else mask << -x
        for c in range(10):
            if shifted & (1 << (9 - c)):
                cells.add((c, y + r))
    return cells


def cells_to_nes(letter, cells):
    for oid, piece in NES_ID_TO_PIECE.items():
        if piece != letter:
            continue
        for (cx, cy) in cells:
            if {(cx + dx, cy + dy) for dx, dy in NES_OFFSETS[oid]} == cells:
                return oid, cx, cy
    raise ValueError(f"no NES orientation for {letter} {sorted(cells)}")


class Rabbit:
    def __init__(self, cli_path=DEFAULT_CLI, playout_count=49, playout_length=2,
                 timeline="X.....", pruning_breadth=20, aggression="safe"):
        if not os.path.exists(cli_path):
            raise FileNotFoundError(f"{cli_path} not found: build rabbit_cli first (see README)")
        self.p = subprocess.Popen([cli_path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.playout_count, self.playout_length = playout_count, playout_length
        self.timeline, self.pruning_breadth, self.aggression = timeline, pruning_breadth, aggression

    def format_request(self, board, level, lines, cur, upcoming):
        if len(upcoming) > 1:
            raise NotImplementedError(
                f"preview {len(upcoming)}: stock StackRabbit GET_MOVE only takes 1 next piece "
                "(extend Rabbit.format_request once the engine accepts longer previews)")
        board_str = "".join("1" if cell else "0" for cell in board.flatten())
        nxt = PIECE_INDEX[upcoming[0]] if upcoming else -1
        return (f"{board_str}|{level}|{lines}|{PIECE_INDEX[cur]}|{nxt}|{self.timeline}|"
                f"{self.playout_count}|{self.playout_length}|{self.pruning_breadth}|"
                f"{self.aggression}|-1|")

    def get_move(self, board, level, lines, cur, upcoming):
        self.p.stdin.write(self.format_request(board, level, lines, cur, upcoming) + "\n")
        self.p.stdin.flush()
        out = self.p.stdout.readline().strip()
        if not out:
            raise RuntimeError("rabbit_cli exited unexpectedly")
        if not out.startswith("["):
            raise RuntimeError(f"rabbit_cli: {out}")
        rot, xo, yo = (int(v) for v in out.strip("[]").split(","))
        if abs(xo) > 1000:
            return None
        return rot, xo, yo

    def close(self):
        if self.p.poll() is None:
            self.p.stdin.close()
            self.p.wait(timeout=5)


def read_bcd(ram, addr, n):
    v = 0
    for i in range(n):
        b = int(ram[addr + i])
        v += (10 ** (2 * i)) * (10 * (b >> 4) + (b & 0x0F))
    return v


def make_env(render=False):
    from gym_tetris.tetris_env import TetrisEnv
    return TetrisEnv(render_mode="human" if render else None)


def _write(ram, addr, value):
    ram[addr] = value
    if addr < 0x0060:
        ram[addr + P1_OFFSET] = value


def _game_over(ram):
    return bool(ram[RAM_CURTAIN]) or ram[RAM_PLAYSTATE] == PLAYSTATE_GAMEOVER


def _apply(board, cells):
    b = board.copy()
    for c, r in cells:
        b[r, c] = True
    full = b.all(axis=1)
    n = int(full.sum())
    if n:
        b = np.vstack([np.zeros((n, 10), dtype=bool), b[~full]])
    return b, n


def _teleport(env, ram, step, oid, x, y, next_id, max_attempts=16, hold_step=16):
    snap = env.unwrapped.dump_state()
    for attempt in range(max_attempts):
        if attempt:
            env.unwrapped.load_state(snap)
            spawn_y = int(ram[RAM_Y])
            for _ in range(attempt * hold_step):
                _write(ram, RAM_FALLTIMER, 0)
                _write(ram, RAM_Y, spawn_y)
                step()
                if ram[RAM_PLAYSTATE] != PLAYSTATE_ACTIVE:
                    return False, attempt
        for addr, v in ((RAM_PIECE, oid), (RAM_X, x), (RAM_Y, y)):
            _write(ram, addr, v)
        if next_id is not None:
            ram[RAM_NEXT] = next_id
        f, ok = 0, True
        while True:
            f += 1
            step(DOWN if f % 2 == 0 else 0)
            active = ram[RAM_PLAYSTATE] == PLAYSTATE_ACTIVE and not _game_over(ram)
            ok = (ram[RAM_X] == x and ram[RAM_PIECE] == oid
                  and (ram[RAM_Y] == y or (active and ram[RAM_Y] == y + 1))
                  and (next_id is None or ram[RAM_NEXT] == next_id))
            if not ok or not active:
                break
        if ok:
            return True, attempt
    return False, max_attempts


def play_game(env, rabbit, shapes, *, seed=0, sequence=None, preview=1, max_pieces=300,
              level=18, nes_level=None, log_every=0, fps=60):
    if sequence is None and preview > 1:
        raise ValueError("ROM piece mode only knows 1 next piece: use a generated sequence for preview > 1")
    env.reset(seed=seed)
    ram = env.unwrapped.ram
    if nes_level is not None:
        _write(ram, RAM_LEVEL, nes_level)
    show = env.unwrapped.render_mode == "human"
    next_frame = time.perf_counter()

    def step(action=0):
        nonlocal frames, next_frame
        frames += 1
        env.step(action)
        if show:
            env.render()
            if fps:
                next_frame = max(next_frame + 1.0 / fps, time.perf_counter() - 0.1)
                delay = next_frame - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
        if frames > limit_total:
            raise RuntimeError("frame limit exceeded (emulator stuck?)")

    frames, limit_total = 0, 40 * (max_pieces + 10) + 10000
    clears = [0, 0, 0, 0, 0]
    placed, desyncs, retries, end = 0, 0, 0, "max_pieces"
    expected = None
    t0 = time.time()

    def wait_spawn():
        while ram[RAM_PLAYSTATE] != PLAYSTATE_ACTIVE and not _game_over(ram):
            step()

    while True:
        wait_spawn()
        board = ram[BOARD_START:BOARD_END].reshape(20, 10) != EMPTY_TILE
        if expected is not None and not np.array_equal(board, expected):
            desyncs += 1
        if _game_over(ram):
            end = "game_over"
            break
        if placed >= max_pieces:
            break

        if sequence is None:
            cur = NES_ID_TO_PIECE[int(ram[RAM_PIECE])]
            upcoming = [NES_ID_TO_PIECE[int(ram[RAM_NEXT])]][:preview]
            next_id = None
        else:
            cur = sequence[placed]
            if cur is None:
                end = "sequence_end"
                break
            upcoming = sequence.window(placed + 1, preview)
            nxt = sequence[placed + 1]
            next_id = SPAWN_ID[nxt] if nxt else None

        lines = read_bcd(ram, RAM_LINES, 2)
        move = rabbit.get_move(board, level, lines, cur, upcoming)
        if move is None:
            end = "no_legal_move"
            break
        cells = placement_cells(shapes, cur, *move)
        oid, x, y = cells_to_nes(cur, cells)
        expected, n_cleared = _apply(board, cells)
        clears[n_cleared] += 1

        ok, n_retries = _teleport(env, ram, step, oid, x, y, next_id)
        retries += n_retries
        if not ok:
            end = "teleport_failed"
            break
        placed += 1
        if log_every and placed % log_every == 0:
            print(f"  {placed} pieces, {read_bcd(ram, RAM_LINES, 2)} lines, "
                  f"score {read_bcd(ram, RAM_SCORE, 3)}", flush=True)

    lines = read_bcd(ram, RAM_LINES, 2)
    return {
        "seed": seed,
        "sequence": sequence.kind if sequence else "rom",
        "preview": preview,
        "pieces": placed,
        "lines": lines,
        "score": read_bcd(ram, RAM_SCORE, 3),
        "singles": clears[1], "doubles": clears[2], "triples": clears[3], "tetrises": clears[4],
        "tetris_rate": round(4 * clears[4] / lines, 4) if lines else 0.0,
        "end_reason": end,
        "nes_level": int(ram[RAM_LEVEL]),
        "desyncs": desyncs,
        "teleport_retries": retries,
        "frames": frames,
        "seconds": round(time.time() - t0, 2),
    }


def add_common_args(ap: argparse.ArgumentParser):
    g = ap.add_argument_group("paths")
    g.add_argument("--stackrabbit", default=DEFAULT_STACKRABBIT, help="StackRabbit checkout")
    g.add_argument("--cli", default=DEFAULT_CLI, help="rabbit_cli executable")
    g = ap.add_argument_group("game")
    g.add_argument("--pieces", type=int, default=300, help="max pieces per game")
    g.add_argument("--sequence", choices=SEQUENCE_KINDS, default="nes",
                   help="piece generator: nes-like / uniform / 7-bag (seeded, identical across "
                        "preview sizes) or rom (NES RNG, timing-dependent). Default: nes")
    g.add_argument("--sequence-file", default=None,
                   help="text file of piece letters (IOLJTSZ, whitespace ignored, # comments)")
    g.add_argument("--level", type=int, choices=(18, 19, 29), default=18,
                   help="level sent to StackRabbit")
    g.add_argument("--nes-level", type=int, default=None,
                   help="NES starting level: gravity, level transitions and score multiplier "
                        "(default: same as --level)")
    g = ap.add_argument_group("engine")
    g.add_argument("--playout-count", type=int, default=49)
    g.add_argument("--playout-length", type=int, default=2)
    g.add_argument("--pruning-breadth", type=int, default=20)
    g.add_argument("--timeline", default="X.....", help="input frame timeline (X..... = 10 Hz tap)")
    g.add_argument("--aggression", default="safe")


def game_kwargs_from_args(args):
    return dict(max_pieces=args.pieces, level=args.level,
                nes_level=args.level if args.nes_level is None else args.nes_level)


def rabbit_from_args(args):
    return Rabbit(args.cli, args.playout_count, args.playout_length, args.timeline,
                  args.pruning_breadth, args.aggression)
