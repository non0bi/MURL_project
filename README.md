# StackRabbit × nes-py: preview-size experiments on NES Tetris

MURL project (Politechnika Warszawska). Research question: **how does the number of preview pieces
(0 = none, 1 = classic NES, up to 5 = modern Tetris) affect a Tetris agent's performance?**

## What the project does

The project is a test bench. It makes a Tetris AI play real NES Tetris by itself, game after game,
and measures how well it plays.

- **The agent** is [StackRabbit](https://github.com/GregoryCannon/StackRabbit), a strong NES Tetris
  AI (search + board evaluation). It is a fixed agent: it does not learn. We study how its results
  change with the information it gets.
- **The game** is the original NES Tetris ROM, running in the open-source
  [nes-py](https://github.com/Kautenja/nes-py) emulator through
  [gym-tetris](https://github.com/Kautenja/gym-tetris). Everything runs headless from Python, and a
  window is optional.
- **The variable** is the preview size: how many upcoming pieces the agent is allowed to see.
- **The control** is the piece sequence. It is generated from a seed and imposed on the game, so
  every preview size plays exactly the same pieces for a given seed. Differences in results then come
  from the preview, not from luck.
- **The output** is one row per game: pieces placed, lines, score, singles/doubles/triples/tetrises,
  tetris rate and why the game ended. `batch.py` runs many seeds × preview sizes in parallel, writes
  a CSV and prints a summary table.

Current status: previews **0 and 1** work with the stock StackRabbit engine. Previews **2–5** need
an engine that accepts a longer list of next pieces. That engine work is in progress in a separate
StackRabbit fork. On the Python side, everything is ready (see
[Preview > 1](#preview--1-engine-hook)).

Early result (8 seeds, up to 1500 pieces, level 18): with preview 1, all 8 games survived 1500
pieces. With preview 0, 6 of 8 games topped out, between 89 and 579 lines.

## Repository layout

| file | what |
|---|---|
| `stackrabbit_nes.py` | core library: NES RAM map, piece sequences, engine wrapper, game loop |
| `run_stackrabbit_nes.py` | play one game and print its stats as JSON |
| `batch.py` | N seeds × several preview sizes → CSV and a summary table |
| `rabbit_cli.cpp` | StackRabbit's C++ engine as a stdin/stdout program (no Node server needed) |
| `build.sh` / `build_msvc.bat` | build `rabbit_cli` with g++ or with MSVC |
| `sequences/example.txt` | example fixed piece sequence |

## Setup

Requires Python ≥ 3.10, git and a C++17 compiler: g++, or Visual Studio 2022 Build Tools on Windows.
MSVC is also needed there to compile nes-py.

```bash
git clone <this repo> && cd <this repo>
git clone https://github.com/GregoryCannon/StackRabbit.git   # or a fork with engine changes
git clone https://github.com/Kautenja/gym-tetris.git          # ships the NES ROM

python -m venv venv
. venv/bin/activate              # Windows: venv\Scripts\activate
pip install -r requirements.txt
pip install "pyglet==1.5.31"     # only for --render: nes-py pins 1.5.21, which crashes on Python 3.13

./build.sh                       # Windows (MSVC): build_msvc.bat
```

Tested with StackRabbit `61ad1da`, gym-tetris `6055618`, nes-py `8d27b09`, on Windows 11 with
Python 3.13 and MSVC 14.44. nes-py must be a recent `master`: the code uses `dump_state`/`load_state`.
StackRabbit, gym-tetris, the ROM, the virtual environment and build outputs are not committed.

## Usage

```bash
# one game (default: NES-like generated sequence, preview 1, level 18)
python run_stackrabbit_nes.py --pieces 300 --seed 42 --snapshot final.png
python run_stackrabbit_nes.py --preview 0 --sequence bag --seed 7 --render   # watch it play (--fps 0: full speed)

# experiment: 20 seeds × preview {0,1}, 8 parallel workers
python batch.py --games 20 --previews 0 1 --pieces 1500 --jobs 8 --out results/preview_0_1.csv
```

Main options (shared by both scripts, see `--help`):

| option | meaning |
|---|---|
| `--preview N` / `--previews N M ...` | number of upcoming pieces given to the agent |
| `--sequence nes\|uniform\|bag\|rom` | piece generator (see below), default `nes` |
| `--sequence-file F` | fixed sequence from a text file |
| `--seed S` / `--games N --seed-start S` | seed(s) for the generated sequence and the ROM RNG |
| `--pieces N` | stop after N pieces |
| `--level 18\|19\|29` | level sent to StackRabbit (it only supports these) |
| `--nes-level L` | NES starting level (gravity, transitions, score); default: same as `--level` |
| `--playout-count`, `--playout-length`, `--timeline`, ... | StackRabbit search parameters |
| `--jobs N` (batch) | number of parallel worker processes |

### Output

Each game produces one CSV row (`batch.py`) or one JSON object (`run_stackrabbit_nes.py`):

| column | meaning |
|---|---|
| `pieces`, `lines`, `score` | pieces placed, lines cleared, NES score |
| `singles` … `tetrises` | number of 1/2/3/4-line clears |
| `tetris_rate` | share of lines cleared by tetrises |
| `end_reason` | why the game ended (see below) |
| `desyncs`, `teleport_retries`, `frames`, `seconds` | diagnostics |

`end_reason` values:

- `max_pieces`: survived until `--pieces`.
- `no_legal_move`: StackRabbit topped out.
- `game_over`: the NES ended the game.
- `sequence_end`: the `--sequence-file` ran out.
- `teleport_failed`: emulator problem, see below. It should never happen.

`desyncs` must stay at 0.

**Use lines and pieces as the main metrics.** The NES score saturates at 999,999, which a good
level-18 game reaches after about 1000 pieces.

## How it works

### Overall loop

```
 Python (stackrabbit_nes.py)                       rabbit_cli (StackRabbit C++)
 ───────────────────────────                       ────────────────────────────
 wait for a new piece (NES RAM)
 read board + lines from RAM
 take current piece + N next pieces
   from the imposed sequence
 build a request  ────────── stdin ──────────────▶  search + evaluate placements
 receive [rot, x, y]  ◀───── stdout ─────────────  best move
 convert to NES coordinates
 write the piece position into RAM ("teleport")
 tap down until the game locks it
 check the board is the one expected
 repeat
```

### 1. The engine as a CLI (`rabbit_cli.cpp`)

StackRabbit's engine is normally called from a Node.js server. `rabbit_cli` includes
`src/cpp_modules/src/main.cpp` directly and becomes a small long-running process. It reads one request
per line on stdin and writes `mainProcess(line, GET_MOVE)` on stdout, as `[rot, xOffset, yOffset]`.
The request uses StackRabbit's "pipe format":

```
board|level|lines|curPiece|nextPiece|inputTimeline|playoutCount|playoutLength|pruningBreadth|aggression|dasCharge|
```

- `board`: 200 characters `0/1`, row by row from the top.
- Piece indices: `I=0 O=1 L=2 J=3 T=4 S=5 Z=6`. `nextPiece=-1` means no preview.
- `level`: 18, 19 or 29 only.
- `dasCharge=-1`: tap mode.
- An `xOffset` above 999999 in the answer means there is no legal move (topped out).

The engine is deterministic: its playouts use fixed canonical piece sequences. The same seed and
options therefore always give the same game.

### 2. Reading the game state from NES RAM

| address | content |
|---|---|
| `$0048` | play state (`1` = a piece is falling, `10` = game over) |
| `$0400-$04C7` | board, 20×10, `0xEF` = empty cell |
| `$0040` / `$0041` / `$0042` | current piece x / y / orientation id |
| `$0060-$0062` | player-1 copy of the same three bytes |
| `$00BF` | next piece (spawn orientation id) |
| `$0050` (2 bytes, BCD) / `$0053` (3 bytes, BCD) | lines / score |
| `$0044` / `$0045` | level / fall timer |
| `$0017-$0018` | RNG seed |

A new piece is detected when the play state switches to `1`.

### 3. Piece sequence and preview

- With a generated sequence (`nes`, `uniform`, `bag`) or `--sequence-file`, Python decides the
  pieces. At every spawn, it writes the current piece into `$0042` and the following one into
  `$00BF`, so the NES "NEXT" box stays consistent. The agent receives the next `--preview N` pieces
  of the sequence. These sequences do not depend on how the agent plays, which is what makes paired
  comparisons possible.
  - `nes` mimics the NES generator: draw 1 of 8, and reroll 1 of 7 on a repeat or on the 8th value.
  - `uniform` draws each piece independently.
  - `bag` is the modern 7-bag.
- `--sequence rom` lets the NES RNG pick the pieces. That RNG advances every frame, so the sequence
  depends on timing, and therefore on the agent's play. This mode only knows 1 next piece; avoid it
  for comparisons.

### 4. Converting and applying the move ("teleport")

StackRabbit's `[rot, xOffset, yOffset]` is converted into board cells. The script uses the piece
shapes (`rowsByRotation`) from `StackRabbit/src/cpp_modules/data/tetrominoes.hpp`, where
`x = 3 + xOffset` and `y = initialY + yOffset`. It then looks for the NES orientation id and pivot
that cover exactly these cells, using the ROM orientation table at `$8A9C`. The script writes
x / y / orientation into RAM (both copies) and taps down until the game locks the piece. The game
itself then clears lines, scores and spawns the next piece.

The piece is placed directly, without controller inputs. The project therefore measures the
agent's *decisions*, not how it executes moves (DAS / tapping). StackRabbit still only proposes
placements that it considers reachable with its `--timeline` at `--level`.

### 5. Consistency check and emulator timing

After each placement, the board that the NES shows at the next spawn is compared with the board
computed in Python (piece added, full rows removed). Each mismatch is counted in `desyncs`.

Writing to RAM is less simple than it looks. nes-py runs a fixed number of CPU cycles per `step()`,
which is slightly different from the real NES frame length. As a result, the step boundary drifts
slowly (about 0.5 cycle per frame) through the game's main loop. Starting roughly 7000–8000 frames
after reset, the boundary sometimes lands in the middle of game logic:

- **Copy loop.** Each frame, the game copies the player-1 state `$0060↔$0040` one byte at a time.
  If the boundary falls inside that loop, the byte in flight in the CPU register is the *old* value
  and overwrites our write. This repeats every frame for a few dozen frames, until the drift moves
  on. A reverted x or orientation byte can make the piece lock in the wrong place, which caused false
  game overs before the fix.
- **Drop routine.** If the boundary splits the drop routine, RAM can briefly show `y+1` before the
  game restores `y`. This is harmless.

The teleport therefore works like a transaction:

1. Take an emulator snapshot (`dump_state`) when the piece spawns.
2. Write the move, then check x, y, orientation and next piece on every frame until the piece locks.
3. If a value is wrong, restore the snapshot. Hold the piece at the top (by resetting the fall
   timer) for 16, 32, 48… frames so the boundary drifts out of the window, then try again
   (`teleport_retries`).

In tests (16 games × 1500 pieces), this gave 0 desyncs and 0 failures, with about 10–15 retries per
long game.

### 6. Batch runs (`batch.py`)

`batch.py` builds the task list seeds × previews and spreads it over `--jobs` worker processes. Each
worker owns one emulator and one `rabbit_cli` process. Rows are written to the CSV as soon as games
finish, then a mean ± standard deviation table is printed per preview size.

## Preview > 1: engine hook

The stock `GET_MOVE` only takes one next piece, so `Rabbit.format_request` (in `stackrabbit_nes.py`)
raises `NotImplementedError` for `preview > 1`. The method already receives `upcoming`, the list of
the N next pieces. Once the engine accepts a longer preview:

1. Point the scripts to the modified engine with `--stackrabbit <fork>` and rebuild `rabbit_cli`.
2. Change only `Rabbit.format_request` so that it sends the whole `upcoming` list in the new format.

## Known limits

- **No controller inputs (teleport)**: we measure decisions, not execution.
- `--level` stays fixed for the engine (18/19/29) while the NES level keeps rising. The NES level
  changes gravity and score, but not placements.
- The NES score caps at 999,999.
- Speed: about 30 pieces/s per worker, plus about 4 s of engine start-up per worker.
