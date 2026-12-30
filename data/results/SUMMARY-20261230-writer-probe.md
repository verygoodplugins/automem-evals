# Does one explicit subsystem name change what a writer can preserve?

The [earlier graph construction trial](SUMMARY-20261230-construction.md) left the service-to-subsystem mapping out of the notes. Two fresh Codex writers each received a different version of the same four synthetic batches, with opaque IDs and the same ordering. They had separate contexts and no supplied questions, labels, previous findings or answer key. One saw “Opal routes jobs through Lark.” The other saw “Opal booking routes jobs through Lark.” Only the 20 route sentences changed.

Both received the following instructions.

> Treat notes as incoming observations. Associate each service route with its current on-call information (including changes or vacancies) using a directed RELATES_TO link from the route. When supported, link the route to the subsystem it belongs to with PART_OF. Avoid guessing. Only emit new associations supported at each day, at least one endpoint must be new that day, no retired records.

The original writer input led to the same [40 responder associations](../../experiments/lifecycle90/associations.json) as the earlier unblinded exercise, with no guesses about membership. The writer who saw subsystem names preserved those same 40 associations plus [20 correct memberships](../../experiments/lifecycle90/writer_explicit.json). Each on-call change, including the ten vacancies, had a corresponding link. This is one prompted writer per condition with the desired link types supplied. It tests whether a writer can preserve the information. It cannot establish how often writers would supply it spontaneously.

## Retrieval

All three fresh VPS stores use the more specific route wording. In the middle condition we remove only the 20 memberships from the writer's choices. That isolates the additional contribution of typed membership when a route already states its subsystem. The earlier unqualified routes use the same responder link set. Retrieval uses the same queries and scoring as the graph construction comparison.

## Use the same word allowance for every comparison

For each question, take the smaller word count used by the two automatic stores. Repack each result at that limit, up to 100 whitespace words and five top-level rows, counting inline text. The scorer still requires all three original texts, even when the subsystem name is now redundant. This tests complete evidence in the reader's context. We did not generate or judge answers.

| Route wording | Links added to automatic enrichment | Named subsystem | Paraphrase | Total |
|---|---|---:|---:|---:|
| Unspecified | None | 0/80 | 0/80 | 0/160 |
| Unspecified | On-call | 4/80 | 14/80 | 18/160 |
| Explicit | None | 0/80 | 0/80 | 0/160 |
| Explicit | On-call | 80/80 | 21/80 | 101/160 |
| Explicit | On-call and membership | 80/80 | 21/80 | 101/160 |

Naming the subsystem helped when the writer also linked the service to its responder. It gained 76 named hits without a loss. On paraphrases it gained 11 and lost four. “Booking” helped much more than “reservations.” The extra 20 memberships changed no individual hit or miss. They did make the relationship visible. The route and both correctly typed links survived together on 99 of 160 questions, including all 80 named questions. If we allow each wording group its own automatic store's word count, the explicit arms with on-call links score 107/160. Six of those paraphrase hits disappear at the common ceiling.

Direct retrieval stayed at 261/270 and history at 20/20 with no lost or gained hits. Changing wording changed the top-level list on 66 direct and four historical questions. For “Who handles escalations for Patch?” the right source fell from first to second at all four checkpoints. For Flame it moved from second to first. Adding either link set with wording held fixed changed no top-level control ranking. Forty ambiguous probes per store had no gold answer and were excluded.

**Recommendation.** Keep defaults unchanged. When the source explicitly states which subsystem a service supports, keeping that wording alongside a link to the current responder is useful. This trial gives no reason to infer missing ownership, require a second link for evidence recall, or rewrite old notes automatically. Ten templated projects, repeated dates, one writer per condition and a synthetic word budget limit the result. Rankings can still move and exact wording matters. The trial does not measure tokenized payloads, production answer quality or spontaneous writer behavior.

## Verification

The three explicit stores ran 490 probes each. All 1,470 initial searches had vector matches, with matching vector digests across these stores. Each enriched 200 synthetic notes using the same pinned [AutoMem build](https://github.com/verygoodplugins/automem/commit/8e825a9df23701c5cfdf587676b86afe43723c6d) with cached BAAI/bge-small-en-v1.5, 384 dimensions. No embedding fallback or paid scoring was used. The optional spaCy model was unavailable, so entity extraction used regex. All five jobs in this comparison passed and confirmed cleanup.

The [probe](../../experiments/lifecycle90/writer_probe.py) builds workers in automatic, contacts and membership modes. Pair each with paths.json using the [reviewed lab procedure](../../experiments/lifecycle90/README.md). To check the saved receipts from experiments/lifecycle90, supply the two original jobs followed by the three explicit jobs.

```sh
python3.12 -B writer_probe.py compare "$HOME/.local/share/automem-bench/receipts" \
  73b9863c19362bee e06cbc8a7e3eb294 931bd6e4d69fafbf f0427ca8d9f56f52 5290984b513e7b3a
```
