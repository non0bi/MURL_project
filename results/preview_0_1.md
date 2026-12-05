# StackRabbit on NES Tetris: preview 0 vs preview 1

Command: `python batch.py --games 20 --previews 0 1 --pieces 1500 --jobs 8 --out results/preview_0_1.csv`

- 20 seeds (0 to 19), NES-like piece generator, level 18
- each seed is played twice, with the **same piece sequence**: preview 0 (no next piece) and preview 1 (next piece known)
- games stop at 1500 pieces if the agent has not topped out
- emulator desyncs: 0 over 40 games

## Summary

| Preview | Games | Pieces placed | Lines | Tetris rate | Topped out |
|---|---|---|---|---|---|
| 0 | 20 | 913 ± 513 | 354 ± 208 | 0.65 ± 0.10 | **16 / 20** |
| 1 | 20 | 1437 ± 227 | 570 ± 93 | 0.77 ± 0.03 | **2 / 20** |

- Preview 1 clears more lines than preview 0 on **17 of 20 seeds** (fewer on 3).
- Paired difference (preview 1 minus preview 0): **+216 lines**, **+524 pieces** on average.
- Score is not compared: the NES caps it at 999,999 and most preview 1 games reach the cap.

## Per seed

| Seed | Preview 0: pieces | Preview 0: lines | Preview 0: end | Preview 1: pieces | Preview 1: lines | Preview 1: end |
|---|---|---|---|---|---|---|
| 0 | 470 | 175 | **topped out** | 1500 | 597 | reached 1500 |
| 1 | 1340 | 522 | **topped out** | 1500 | 595 | reached 1500 |
| 2 | 1500 | 599 | reached 1500 | 1500 | 597 | reached 1500 |
| 3 | 1478 | 579 | **topped out** | 1500 | 594 | reached 1500 |
| 4 | 408 | 149 | **topped out** | 1500 | 598 | reached 1500 |
| 5 | 1500 | 594 | reached 1500 | 1500 | 597 | reached 1500 |
| 6 | 379 | 139 | **topped out** | 1500 | 595 | reached 1500 |
| 7 | 255 | 89 | **topped out** | 1500 | 596 | reached 1500 |
| 8 | 1225 | 478 | **topped out** | 1500 | 595 | reached 1500 |
| 9 | 682 | 259 | **topped out** | 1500 | 597 | reached 1500 |
| 10 | 1500 | 596 | reached 1500 | 1500 | 597 | reached 1500 |
| 11 | 189 | 61 | **topped out** | 1500 | 598 | reached 1500 |
| 12 | 1500 | 597 | reached 1500 | 1500 | 595 | reached 1500 |
| 13 | 74 | 15 | **topped out** | 1500 | 596 | reached 1500 |
| 14 | 1227 | 477 | **topped out** | 1233 | 479 | **topped out** |
| 15 | 658 | 250 | **topped out** | 508 | 189 | **topped out** |
| 16 | 1107 | 429 | **topped out** | 1500 | 593 | reached 1500 |
| 17 | 426 | 156 | **topped out** | 1500 | 593 | reached 1500 |
| 18 | 1133 | 439 | **topped out** | 1500 | 594 | reached 1500 |
| 19 | 1204 | 469 | **topped out** | 1500 | 598 | reached 1500 |
