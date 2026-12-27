# Historical response agreement

This offline control measures how much of a previously visible response and an extractive reader's answer survive replay. A prior response records what an earlier client returned. It may have missed evidence, surfaced old facts or reflected different model and corpus versions. Agreement cannot establish answer correctness or choose the better policy.

## Development reference

The fixed development sample contains one explicit recall per selected session and template group. Historical logging included structured packets, older text-only formats, successful empty responses and calls without saved outputs. All sampled requests linked uniquely. The reader abstained on some nonempty packets as well as on empty responses.

The [linker](observed.py) follows parent sessions and matches the sampled session group, exact UTC instant and complete canonical tool arguments. It opens a standalone SQLite backup in immutable read-only mode. Only successful recognized recalls qualify. It reads output bodies only for uniquely matched development records. A missing output is excluded from observed comparisons. A successful zero-hit result remains in scope.

The parser accepts the observed numbered, detailed, legacy detailed and item layouts. It validates UUID boundaries, available counts, rank order and agreement with structured results when present. It excludes malformed or inconsistent packets. For the visible-only records these checks cannot detect a well-formed but incomplete log. The stored per-case file preserves ordered IDs, visible spans, a digest of the complete text, reader quote and source rank. Clipped previews remain clipped.

## Static snapshot check

The [fixed BGE replay](semantic.py) exposed a client behavior that affected the comparison. When the response budget omitted results, the client retained the original total in `structuredContent.count`. The comparison uses only visible IDs and text.

When a packet omits rows, the parser checks the budget trailer against the visible rows, the header when present, and the explicit structured truncation fields when available. It accepts a structured count equal to either the verified original total or the displayed count. Structured IDs must match the displayed sequence exactly. The report lists omitted rows and affected packets separately as `omitted_rows` and `clipped_packets`. An inconsistent packet increments `unparsed` and contributes neither an abstention nor a zero-hit result.

The static replay changed retrieved evidence and reader selections. Some earlier quotes remained visible even when the reader selected a different excerpt. The static snapshot and local proxy encoder differ from the original serving environment, so these changes do not isolate decay effects. Keep numerical findings in the private report.

## Frozen reader and interpretation

The reader receives the query or joined queries, falling back to the last available pre-call intent for filter-only requests. The sole evidence channel is the complete newline-joined MCP text. It never sees review fields, later replies, stored metadata outside the text, arm names or reference answers. After removing recognized presentation metadata it selects a sentence by distinct case-folded word overlap, excluding short tokens and a fixed list of common words. It requires two matches, or one for a single-term question. Ties follow display order. It abstains on insufficient overlap and checks each quote verbatim against the rendered text. Lexical overlap cannot resolve negation, obsolescence, scope or conflicting facts. This control is independent of generation and has no human quality calibration.

Each pair compares only jointly usable cases by original sample index. Counts are directional, with the left side as the reference.

* `same_visible` counts exact complete text matches, including empty responses. `same_nonempty_ranks` and `same_nonempty_spans` exclude empty matches. `same_first` uses both-nonempty cases as its denominator.
* `common_top5` counts shared IDs within each pair's first five rows, including repeated occurrences up to the smaller multiplicity. Divide by `left_top5` for the fraction preserved. `same_spans_any_rank` and `left_spans` apply the same rule to complete visible excerpts at all ranks, independent of ID mapping.
* `same_answer` counts identical nonempty quotes among `both_answered`. `left_quote_in_right_evidence` includes cases where a different answer was selected even though the earlier quote was still visible. Its denominator is `both_answered + lost_answer`. `lost_answer`, `gained_answer` and `both_abstained` describe changes in extraction, without judging their desirability.

## Reproduce privately

Run from the evaluation checkout using Python 3.12. Bind `INPUTS` to an owner-only locator JSON naming the closed `db` and the `sample` directory. Only `development.json` is read from the sample. Bind `PRIVATE_ROOT` to an owner-only local workspace outside Git and `REPLAY` to the frozen replay directory. Each packet file holds an array with the original zero-based `index` and the full `packet` response. Use a fresh output directory per invocation.

```sh
umask 077
python3.12 -B -m unittest experiments.local_pilot.test_observed
python3.12 -B -m experiments.local_pilot.historical.observed \
  --inputs "$INPUTS" --output "$PRIVATE_ROOT/reference-only"
python3.12 -B -m experiments.local_pilot.historical.observed \
  --inputs "$INPUTS" --output "$PRIVATE_ROOT/paired-observations" \
  --stock "$REPLAY/arm-stock/packets.json" \
  --slow "$REPLAY/arm-slow/packets.json" \
  --fast "$REPLAY/arm-fast/packets.json"
```

The command prints aggregate counts only. Keep both generated files private. No tokenizer, embedding service, model, network connection or running database is required.
