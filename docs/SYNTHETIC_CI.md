# PR checks for the evaluation harness

Every pull request runs [the offline suites](../.github/workflows/synthetic.yml) on an ephemeral GitHub-hosted Ubuntu runner. The Actions summary reports tests, skips and status per suite. A failing command, empty suite or completely skipped suite fails the job. Some third-party benchmark dependencies are optional.

From the checkout root, use Python 3.12 and the standard library.

```sh
for suite in scripts runners experiments/graph_value_probe experiments/original_index_eval; do
  python3.12 -B -m unittest discover -s "$suite" -p 'test_*.py' || exit 1
done
```

The session fixture exercises all three request shapes, both manifest directions, first-hit rank, top-k misses and empty responses. The graph controls check historical evidence and stale or foreign inline text. Seed tests exercise validity windows. The HTTP boundary is mocked. These counts describe harness behavior, not retrieval quality on a live server.

Product PRs need their own checks in AutoMem. This workflow has read-only repository access, no private inputs, no service credentials, no persistent runner and no mechanism to dispatch lab jobs. Trusted synthetic runs use separately approved revisions.
