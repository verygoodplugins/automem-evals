# Can we shorten a conversation without losing the answer?

**Keep the current reader as the default.** The most promising experiment shortened 162 of 500 LongMemEval-S prompts, saved 23.6% of input tokens and improved six answers on balance. It preserved every previously correct single-session answer. Only 29 single-session prompts changed, and the selector spent about 2.35 seconds scoring a question on the two-CPU VPS. We need evidence that the gain holds up before incurring that cost.

## What changed for a user?

A question asked where the user redeemed a coupon for coffee creamer. With the full history, the reader connected the coupon to a discussion of Target. Shortening every conversation left the marked coupon statement in place, yet the reader said it could not identify the store. Selective shortening left this question alone. A citation surviving selection does not guarantee that the reader will draw the same conclusion.

The [overnight comparison](SUMMARY-20270102-overnight.md#where-the-reader-loses-the-answer) suggested that distracting context was hiding useful evidence. Sending only the first three sessions lost too many sources. This time we kept the same ten candidates, their order, date headers, first session and every user turn. The server, search weights, stored memories and retrieval ranks were unchanged.

## Answer quality and budget

| Reader input | Correct / 500 | Gained | Lost | Direct / 156 | Direct gains / losses | Input tokens | Saved |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original ten sessions | 352 | — | — | 130 | — | 14,123,128 | — |
| First three sessions | 338 | 36 | 50 | 129 | 8 / 9 | 4,434,167 | 68.6% |
| Shorten every prompt | 377 | 45 | 20 | 137 | 10 / 3 | 3,848,269 | 72.8% |
| Shorten selected prompts | 358 | 14 | 8 | 133 | 3 / 0 | 10,789,326 | 23.6% |
| Selected prompts without extra replies | 356 | 15 | 11 | 131 | 2 / 1 | 10,579,899 | 25.1% |

Each comparison is paired against the original ten. A gain means a failed answer passed. A loss means a passing answer failed. Direct includes all single-session user, assistant and preference questions, including abstentions. The acceptance criteria were more passes overall, no loss of any previously correct direct answer, and no prompt exceeding its own original token count. Only the selective version retaining extra replies met all three. Every prompt stayed within budget across every method. Prompt tokens include the question and instructions. Output limits were unchanged.

| Question type | Count | Original | Shorten all | Selective | Selective gains / losses |
|---|---:|---:|---:|---:|---:|
| Multiple sessions | 133 | 83 | 87 | 86 | 9 / 6 |
| Time and sequence | 133 | 80 | 90 | 79 | 1 / 2 |
| Updated facts | 78 | 59 | 63 | 60 | 1 / 0 |
| User statements | 70 | 62 | 66 | 64 | 2 / 0 |
| Assistant statements | 56 | 55 | 55 | 55 | 0 / 0 |
| Preferences | 30 | 13 | 16 | 14 | 1 / 0 |

All eight selective losses had a cited session ranked first. Six required combining sessions and two involved time. Across all 395 answerable questions with a first-place citation, the selective version gained eight and lost eight. A correct first result is a different test from a single-session question. Of 30 questions requiring abstention, the selective version preserved all 29 previously correct answers. Neither version passed the remaining question.

## How we chose the excerpts

- **Shorten all.** Keep the top session, user turns and short replies of 12 characters or fewer. Score each remaining reply against the question using the first 600 characters of the preceding user message, when available, and 240 of the reply. Keep the three highest-scoring replies across the other nine sessions in their original positions. Replace each omitted reply with `[…]`.
- **Selective.** First compare the question with eight hand-written examples requiring synthesis and eight direct examples using the same BGE model. Compare the mean similarity to the two closest examples on each side. Shorten when synthesis leads by at least 0.025. The [examples and worker](evidence-selection-20270102/selector.py) were fixed before scoring. The English examples have not been tested across languages. No benchmark type, answer, citation, turn label or ID informed selection.
- **Cheaper control.** After seeing early outcomes we tried the same 162 prompts without the three extra replies. The [query-only timing run](evidence-selection-20270102/timing.csv) reproduced all 500 routing margins. It took a median 44.7 ms to encode and route one question, excluding model startup and prompt assembly. This version dropped one answer-bearing assistant turn and lost one previously correct direct answer. Compared with retaining the extra replies it gained nine answers and lost eleven.

All 836 marked turns retrieved for 470 answerable questions survived both versions with extra replies. Keeping user turns and short replies alongside the first session already covered 831. The first three sessions alone covered 713. All marked turns were present on 433 questions, yet all cited sessions were present on only 430. The two annotations differ. Neither can replace checking actual answers.

## What we can conclude

The selective policy gained 1.2 percentage points overall. Fourteen gains versus eight losses give a two-sided exact paired sign test of about 0.29, assuming independent questions. The 29 changed direct prompts included just 22 previously correct answers. The absence of observed losses is encouraging and still leaves considerable uncertainty. These are exploratory runs with one generation per distinct prompt and one judge.

Keep the selector experimental. The most useful next check would be a separate set of direct questions whose answers depend on surrounding assistant explanations. Reuse passage embeddings if timing that design. The current worker recomputes them on every question. Neither VPS measurement includes retrieval or the hosted reader.

## Evidence and reproduction

Seven [VPS jobs](evidence-selection-20270102/receipts.csv) scored 26,480 candidate replies with BAAI/bge-small-en-v1.5, 384 dimensions. The eighth tested query routing. All eight cleaned up with no fallback. The jobs used [the same pinned AutoMem revision](https://github.com/verygoodplugins/automem/commit/a598b410e328c4988baaf0e8425a5f1eeb71b755) and verified overnight rankings. These results isolate reader context selection. They do not measure a new retrieval algorithm.

A trusted local client reconstructed messages from validated indices and the reviewed public source. Luna (`gpt-6-luna`) used the same answer prompt and GPT-5.4 mini (`gpt-5.4-mini-2026-03-17`) graded individual answers against references without policy labels. We reused identical inputs from the overnight cache, including 338 unchanged prompts in each selective version. All 500 questions received a verdict in every condition. The [usage record](evidence-selection-20270102/usage.csv) counts 662 new generations and 399 new judgments. The conservative cost was $0.7923 within the $0.85 allowance. At conservative rates both experiments together used $4.896 of the original $5.

[Aggregate results](evidence-selection-20270102/comparison.csv) cover the full, short, excerpt, gated and lean policies in table order. Subsets overlap. [Rebuild the eight fixtures](evidence-selection-20270102/rebuild.py) with the public cleaned dataset and the original local overnight `ranks.csv`. [Recount](evidence-selection-20270102/recount.py) takes the local `routed.csv` and checks its digest before comparing all outcomes. These commands require no paid calls. The raw rows and model outputs stay outside Git.
