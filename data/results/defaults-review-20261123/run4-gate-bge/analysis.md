## Measurement 1: component distributions (gate0, deep pass at harness limits 50/75/100)

Questions with a deep pass: 822 of 1536 (random sample, seed 7). (question, gold dialog) pairs: 1247; gold IDs with no stored memory (malformed in dataset): 2; retrieved in deep pass: 634 (50.9% of matchable).

### Gold-evidence memories returned by /recall

| set | n | min | p5 | p10 | p25 | median | <0.40 | <0.30 | <0.20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gold evidence | 634 | 0.474 | 0.583 | 0.615 | 0.664 | 0.711 | 0.00% (0) | 0.00% (0) | 0.00% (0) |
| gold vector | 634 | 0.472 | 0.576 | 0.600 | 0.636 | 0.677 | 0.00% (0) | 0.00% (0) | 0.00% (0) |
| gold keyword | 634 | 0.000 | 0.167 | 0.222 | 0.333 | 0.500 | 34.23% (217) | 21.61% (137) | 6.78% (43) |
| gold metadata | 634 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 100.00% (634) | 100.00% (634) | 100.00% (634) |
| gold exact | 634 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 85.33% (541) | 85.33% (541) | 85.33% (541) |

### Non-gold results at ranks 1-10 (same queries)

| set | n | min | p5 | p10 | p25 | median | <0.40 | <0.30 | <0.20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| non-gold evidence | 7781 | 0.125 | 0.537 | 0.562 | 0.607 | 0.667 | 0.04% (3) | 0.04% (3) | 0.03% (2) |
| non-gold vector | 7781 | 0.000 | 0.536 | 0.559 | 0.605 | 0.658 | 0.05% (4) | 0.05% (4) | 0.05% (4) |
| non-gold keyword | 7781 | 0.000 | 0.222 | 0.250 | 0.333 | 0.429 | 43.19% (3361) | 18.97% (1476) | 1.99% (155) |
| non-gold metadata | 7781 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 100.00% (7781) | 100.00% (7781) | 100.00% (7781) |
| non-gold exact | 7781 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 72.68% (5655) | 72.68% (5655) | 72.68% (5655) |

Component supplying max(evidence): gold {'keyword': 142, 'vector': 492}; non-gold top-10 {'keyword': 2364, 'vector': 5417}

Gold evidence by match_type:

| set | n | min | p5 | p10 | p25 | median | <0.40 | <0.30 | <0.20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gold evidence [vector] | 634 | 0.474 | 0.583 | 0.615 | 0.664 | 0.711 | 0.00% (0) | 0.00% (0) | 0.00% (0) |

### Full-pool raw cosine (Qdrant, server's bge-base query embedding) for EVERY stored gold memory

| set | n | min | p5 | p10 | p25 | median | <0.40 | <0.30 | <0.20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all gold cosine | 2358 | 0.332 | 0.524 | 0.552 | 0.599 | 0.651 | 0.04% (1) | 0.00% (0) | 0.00% (0) |
| gold cosine, retrieved in deep pass | 634 | 0.445 | 0.562 | 0.587 | 0.635 | 0.681 | 0.00% (0) | 0.00% (0) | 0.00% (0) |
| gold cosine, not retrieved in deep pass | 611 | 0.449 | 0.502 | 0.534 | 0.573 | 0.623 | 0.00% (0) | 0.00% (0) | 0.00% (0) |

Gold memories with evidence < 0.40 (first 15 of 0):


## Measurement 2: gold rank at limit 10

| arm | questions | gold@5 | gold@10 | MRR(first gold) | results relevance_gated | lists changed vs gate0 |
|---|---:|---:|---:|---:|---:|---:|
| gate0 | 1536 | 46.55% | 52.67% | 0.3649 | 0 | 0 |
| gate040 | 1536 | 46.61% | 52.73% | 0.3654 | 0 | 11 |
| gate0_repeat | 1536 | 46.88% | 52.99% | 0.3674 | 0 | 16 |

Paired vs gate0 (first-gold rank; missing = rank 11):

| arm | moved up | moved down | same | sign-test p | ΔMRR | ΔMRR 95% bootstrap CI | gold@5 gained/lost | gold@10 gained/lost |
|---|---:|---:|---:|---:|---:|---|---|---|
| gate040 | 3 | 2 | 1531 | 1.000 | +0.0005 | (-0.0016, +0.0030) | 3/2 | 3/2 |
| gate0_repeat | 7 | 2 | 1527 | 0.180 | +0.0025 | (-0.0003, +0.0058) | 7/2 | 7/2 |
