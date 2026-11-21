import argparse
import csv
import multiprocessing as mp
import os
import statistics
import sys
import time
import traceback

import stackrabbit_nes as sr

FIELDS = ["seed", "sequence", "preview", "pieces", "lines", "score", "singles", "doubles",
          "triples", "tetrises", "tetris_rate", "end_reason", "nes_level", "desyncs",
          "teleport_retries", "frames", "seconds", "error"]

_worker = {}


def _init_worker(args):
    _worker["args"] = args
    _worker["shapes"] = sr.load_stackrabbit_shapes(args.stackrabbit)
    _worker["rabbit"] = sr.rabbit_from_args(args)
    _worker["env"] = sr.make_env()


def _run(task):
    seed, preview = task
    a = _worker["args"]
    try:
        seq = sr.make_sequence(a.sequence, seed, a.sequence_file)
        return sr.play_game(_worker["env"], _worker["rabbit"], _worker["shapes"], seed=seed,
                            sequence=seq, preview=preview, **sr.game_kwargs_from_args(a))
    except Exception as e:
        traceback.print_exc()
        return {"seed": seed, "preview": preview, "error": f"{type(e).__name__}: {e}"}


def summarize(rows):
    print(f"\n{'preview':>7} {'games':>5} {'pieces':>14} {'lines':>14} {'score':>18} "
          f"{'tetris rate':>11} {'topouts':>7}")
    for p in sorted({r["preview"] for r in rows}):
        rs = [r for r in rows if r["preview"] == p and not r.get("error")]
        if not rs:
            continue

        def ms(k, fmt="{:.0f}"):
            v = [float(r[k]) for r in rs]
            sd = statistics.stdev(v) if len(v) > 1 else 0.0
            return f"{fmt.format(statistics.mean(v))} ± {fmt.format(sd)}"

        topouts = sum(r["end_reason"] in ("game_over", "no_legal_move") for r in rs)
        print(f"{p:>7} {len(rs):>5} {ms('pieces'):>14} {ms('lines'):>14} {ms('score'):>18} "
              f"{ms('tetris_rate', '{:.2f}'):>11} {topouts:>7}")
    errors = [r for r in rows if r.get("error")]
    if errors:
        print(f"{len(errors)} game(s) failed, see the 'error' column")


def main():
    ap = argparse.ArgumentParser(description="Run N seeds x several preview sizes, one CSV row per game.")
    sr.add_common_args(ap)
    ap.add_argument("--games", type=int, default=10, help="number of seeds")
    ap.add_argument("--seed-start", type=int, default=0)
    ap.add_argument("--previews", type=int, nargs="+", default=[0, 1], help="preview sizes to compare")
    ap.add_argument("--jobs", type=int, default=1, help="parallel worker processes")
    ap.add_argument("--out", default="results.csv")
    args = ap.parse_args()

    if args.sequence == "rom" and not args.sequence_file and max(args.previews) > 1:
        ap.error("--sequence rom only supports previews 0 and 1")
    if args.sequence_file and args.games > 1:
        print("note: --sequence-file gives the same sequence to every seed", file=sys.stderr)

    tasks = [(s, p) for s in range(args.seed_start, args.seed_start + args.games) for p in args.previews]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    rows, t0 = [], time.time()
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        with mp.Pool(args.jobs, initializer=_init_worker, initargs=(args,)) as pool:
            for i, row in enumerate(pool.imap_unordered(_run, tasks), 1):
                row.setdefault("sequence", "file" if args.sequence_file else args.sequence)
                rows.append(row)
                w.writerow(row)
                f.flush()
                status = row.get("error") or (f"{row['pieces']} pieces, {row['lines']} lines, "
                                              f"{row['end_reason']}, {row['seconds']}s")
                print(f"[{i}/{len(tasks)}] seed {row['seed']} preview {row['preview']}: {status}",
                      flush=True)
    print(f"\nwrote {args.out} ({len(rows)} games, {time.time() - t0:.0f}s)")
    summarize(rows)


if __name__ == "__main__":
    main()
