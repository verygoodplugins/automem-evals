# MemOps evidence retrieval on the VPS

## Verified jobs

All jobs passed and cleaned up. Matched scores count results shared with the zero-weight control. Max error is the largest difference between the observed score and the predicted score after adding the weighted relevance component.

| Sample | Job | Writes | Queries | Worker seconds | Matched scores | Max error |
|---|---|---|---|---|---|---|
| Wiring | `31afd9cfc7e38783` | 60 | 25 | 6.4 | 0 | 0 |
| A02 short | `b8e2f68cd2653d22` | 60 | 325 | 10.6 | 1990 | 3e-07 |
| A02 | `14bbf7d85ecf7678` | 1328 | 325 | 63.4 | 1675 | 3e-07 |
| B01 | `3433f7c2ccc5aea4` | 1353 | 325 | 82.9 | 1749 | 3e-07 |
| C10 | `9586b3ff56f59753` | 1353 | 325 | 73.1 | 1775 | 2e-07 |
| D05 | `4d51cf7163ccd5ed` | 1393 | 325 | 71.6 | 1715 | 3e-07 |
| A02 with corrections and reflections | `271495338cc7a508` | 1330 | 325 | 69.9 | 1676 | 3e-07 |
| A02 with corrections, reflections and links | `ecdeea2207572e8c` | 1330 | 325 | 63.1 | 1667 | 3e-07 |
| A02 at 0.25 | `43b8a84fb499cd03` | 1328 | 175 | 53.8 | 382 | 2e-07 |
| B01 at 0.25 | `5a174eba8b0d8fa2` | 1353 | 175 | 71.2 | 416 | 2e-07 |
| C10 at 0.25 | `2759eec7e123414b` | 1353 | 175 | 61.1 | 417 | 2e-07 |
| D05 at 0.25 | `f77ca87f29baab63` | 1393 | 175 | 62.0 | 392 | 2e-07 |

The short pilot found evidence for 25 of 25 questions, including all cited turns for 17.

## End of history

Hit counts questions with at least one cited turn in the prefix. All counts questions with every cited turn in the first ten results. Better and worse count questions that gained or lost cited turns compared with zero. Each question contributes its own citations.

100 questions · 359 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 45 | 156 | 94 | 231 | 33 | 100 | 0.562 | 0 / 0 |
| 0.05 | 45 | 145 | 88 | 218 | 32 | 100 | 0.541 | 2 / 13 |
| 0.10 | 44 | 141 | 86 | 209 | 31 | 99 | 0.521 | 3 / 18 |
| 0.20 | 35 | 121 | 80 | 186 | 25 | 95 | 0.453 | 1 / 33 |
| 0.25 | 32 | 110 | 75 | 162 | 20 | 87 | 0.405 | 0 / 41 |
| 0.35 | 21 | 91 | 67 | 136 | 19 | 81 | 0.332 | 0 / 51 |

Each breakdown groups the same 100 questions. Counts use the first five results.

| Group | Questions | Cited turns | Found at 0 | Found at 0.25 | Better / worse |
|---|---|---|---|---|---|
| Topic · A02 | 25 | 93 | 38 | 27 | 0 / 8 |
| Topic · B01 | 25 | 91 | 43 | 33 | 0 / 10 |
| Topic · C10 | 25 | 93 | 39 | 29 | 0 / 9 |
| Topic · D05 | 25 | 82 | 36 | 21 | 0 / 14 |
| Operation · Forget | 20 | 80 | 34 | 22 | 0 / 12 |
| Operation · Reflect | 20 | 87 | 26 | 14 | 0 / 11 |
| Operation · Remember | 24 | 72 | 34 | 30 | 0 / 3 |
| Operation · TrajectoryOps | 20 | 69 | 34 | 21 | 0 / 10 |
| Operation · Update | 16 | 51 | 28 | 23 | 0 / 5 |
| State mode · current | 56 | 185 | 88 | 64 | 0 / 20 |
| State mode · history | 44 | 174 | 68 | 46 | 0 / 21 |

152 swaps at weight 0.25. Median age of entering turns was 3.0 days, compared with 31.0 days for displaced turns.

### A02 short

25 questions · 93 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 13 | 49 | 24 | 82 | 17 | 25 | 0.700 | 0 / 0 |
| 0.05 | 13 | 49 | 24 | 81 | 16 | 25 | 0.693 | 0 / 0 |
| 0.10 | 13 | 49 | 24 | 81 | 16 | 25 | 0.692 | 0 / 0 |
| 0.20 | 13 | 48 | 24 | 81 | 16 | 25 | 0.693 | 0 / 1 |
| 0.35 | 13 | 48 | 24 | 80 | 15 | 25 | 0.685 | 0 / 1 |

### A02 with corrections and reflections

25 questions · 93 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 13 | 35 | 22 | 55 | 7 | 24 | 0.540 | 0 / 0 |
| 0.05 | 12 | 36 | 22 | 53 | 7 | 24 | 0.524 | 2 / 1 |
| 0.10 | 11 | 36 | 22 | 48 | 5 | 24 | 0.485 | 3 / 2 |
| 0.20 | 9 | 29 | 21 | 42 | 4 | 23 | 0.415 | 0 / 5 |
| 0.35 | 6 | 20 | 17 | 28 | 2 | 20 | 0.273 | 0 / 11 |

### A02 with corrections, reflections and links

25 questions · 93 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 13 | 36 | 22 | 56 | 7 | 25 | 0.553 | 0 / 0 |
| 0.05 | 12 | 37 | 22 | 54 | 7 | 25 | 0.537 | 2 / 1 |
| 0.10 | 11 | 37 | 22 | 49 | 5 | 25 | 0.498 | 3 / 2 |
| 0.20 | 9 | 33 | 23 | 46 | 4 | 24 | 0.443 | 3 / 5 |
| 0.35 | 6 | 26 | 20 | 36 | 3 | 22 | 0.332 | 3 / 10 |

For the 14 link endpoints, mean stored relevance went from 0.337 to 0.421. 14 increased.

## After 30 more days

Hit counts questions with at least one cited turn in the prefix. All counts questions with every cited turn in the first ten results. Better and worse count questions that gained or lost cited turns compared with zero. Each question contributes its own citations.

100 questions · 359 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 45 | 156 | 94 | 231 | 33 | 100 | 0.562 | 0 / 0 |
| 0.05 | 45 | 151 | 91 | 226 | 31 | 100 | 0.556 | 0 / 5 |
| 0.10 | 45 | 149 | 90 | 225 | 31 | 100 | 0.553 | 1 / 8 |
| 0.20 | 45 | 144 | 88 | 220 | 32 | 100 | 0.545 | 1 / 13 |
| 0.25 | 45 | 145 | 88 | 218 | 32 | 100 | 0.541 | 2 / 13 |
| 0.35 | 44 | 143 | 86 | 214 | 32 | 99 | 0.530 | 2 / 15 |

Each breakdown groups the same 100 questions. Counts use the first five results.

| Group | Questions | Cited turns | Found at 0 | Found at 0.25 | Better / worse |
|---|---|---|---|---|---|
| Topic · A02 | 25 | 93 | 38 | 39 | 2 / 1 |
| Topic · B01 | 25 | 91 | 43 | 39 | 0 / 4 |
| Topic · C10 | 25 | 93 | 39 | 34 | 0 / 5 |
| Topic · D05 | 25 | 82 | 36 | 33 | 0 / 3 |
| Operation · Forget | 20 | 80 | 34 | 31 | 0 / 3 |
| Operation · Reflect | 20 | 87 | 26 | 24 | 2 / 4 |
| Operation · Remember | 24 | 72 | 34 | 32 | 0 / 2 |
| Operation · TrajectoryOps | 20 | 69 | 34 | 31 | 0 / 3 |
| Operation · Update | 16 | 51 | 28 | 27 | 0 / 1 |
| State mode · current | 56 | 185 | 88 | 81 | 1 / 8 |
| State mode · history | 44 | 174 | 68 | 64 | 1 / 5 |

### A02 short

25 questions · 93 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 13 | 49 | 24 | 82 | 17 | 25 | 0.700 | 0 / 0 |
| 0.05 | 13 | 49 | 24 | 82 | 17 | 25 | 0.700 | 0 / 0 |
| 0.10 | 13 | 49 | 24 | 82 | 17 | 25 | 0.699 | 0 / 0 |
| 0.20 | 13 | 49 | 24 | 81 | 16 | 25 | 0.693 | 0 / 0 |
| 0.35 | 13 | 49 | 24 | 81 | 16 | 25 | 0.691 | 0 / 0 |

### A02 with corrections and reflections

25 questions · 93 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 13 | 35 | 22 | 55 | 7 | 24 | 0.540 | 0 / 0 |
| 0.05 | 12 | 34 | 21 | 55 | 7 | 24 | 0.533 | 0 / 1 |
| 0.10 | 12 | 35 | 22 | 55 | 7 | 24 | 0.532 | 1 / 1 |
| 0.20 | 12 | 35 | 22 | 53 | 7 | 24 | 0.523 | 1 / 1 |
| 0.35 | 11 | 36 | 22 | 51 | 7 | 24 | 0.506 | 2 / 1 |

### A02 with corrections, reflections and links

25 questions · 93 cited turns

| Weight | Hit at 1 | Cited in 5 | Hit at 5 | Cited in 10 | All in 10 | Hit at 10 | nDCG@10 | Better / worse at 5 |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 13 | 36 | 22 | 56 | 7 | 25 | 0.553 | 0 / 0 |
| 0.05 | 12 | 37 | 22 | 57 | 7 | 25 | 0.552 | 2 / 1 |
| 0.10 | 12 | 38 | 22 | 57 | 7 | 25 | 0.551 | 3 / 1 |
| 0.20 | 12 | 38 | 22 | 54 | 7 | 25 | 0.537 | 3 / 1 |
| 0.35 | 11 | 39 | 23 | 54 | 7 | 25 | 0.529 | 4 / 2 |

For the 14 link endpoints, mean stored relevance went from 0.197 to 0.237. 14 increased.
