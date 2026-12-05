import argparse
import json

from stackrabbit_nes import (add_common_args, game_kwargs_from_args, load_stackrabbit_shapes,
                             make_env, make_sequence, play_game, rabbit_from_args)


def main():
    ap = argparse.ArgumentParser(description="Play one game of NES Tetris with StackRabbit.")
    add_common_args(ap)
    ap.add_argument("--seed", type=int, default=0, help="seed for the piece sequence and the ROM RNG")
    ap.add_argument("--preview", type=int, default=1, help="number of next pieces shown to the agent")
    ap.add_argument("--render", action="store_true", help="open a window to watch the game")
    ap.add_argument("--fps", type=float, default=60, help="playback speed with --render (0 = as fast as possible)")
    ap.add_argument("--snapshot", default=None, help="save a PNG of the final screen")
    ap.add_argument("--log-every", type=int, default=25, help="progress line every N pieces (0 = off)")
    args = ap.parse_args()

    shapes = load_stackrabbit_shapes(args.stackrabbit)
    rabbit = rabbit_from_args(args)
    env = make_env(render=args.render)
    try:
        seq = make_sequence(args.sequence, args.seed, args.sequence_file)
        if seq is not None:
            print("sequence:", seq.prefix(40), "...")
        res = play_game(env, rabbit, shapes, seed=args.seed, sequence=seq, preview=args.preview,
                        log_every=args.log_every, fps=args.fps, **game_kwargs_from_args(args))
        print(json.dumps(res, indent=2))
        if args.snapshot:
            from PIL import Image
            Image.fromarray(env.unwrapped.screen.copy()).save(args.snapshot)
            print("saved", args.snapshot)
    finally:
        env.close()
        rabbit.close()


if __name__ == "__main__":
    main()
