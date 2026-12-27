"""Validate the stable results of a local reproduction without printing any text."""

from pathlib import Path
import json

base = Path(__file__).resolve().parent


def load(folder, name):
    return json.loads((base / folder / (name + ".json")).read_text())


for name in ["retention", "dream", "diamond", "cluster", "calibration", "geometry"]:
    assert load("checks", name) == load("results", name), name
for name in ["expiry", "no_expiry"]:
    for field in ["enriched", "after_jobs", "eligible_day7", "eligible_day390"]:
        assert load("checks", name)[field] == load("results", name)[field], (
            name,
            field,
        )
for name in ["decay_0", "decay_0.2"]:
    a = load("checks", name)
    assert a["checkpoints"] == load("results", name)["checkpoints"]
    assert a["default_forget"]["preserved"] == 3
    assert a["dry_run_archive_031"]["protected"] == ["insight", "brief"]
    assert (a["scores_day_1"] == a["scores_day_540"]) == (name == "decay_0")
p = load("checks", "payload")
assert p["diamond"]["api_repetitions"] == 3
assert p["diamond"]["text"]["phrase_copies_text"] == 1
assert p["long"]["text"]["first_content_chars"] == 401
assert p["long"]["text"]["delta_removing_only_tags"] == 2600
assert p["fetch"]["text"]["first_content_chars"] == 8280
print("Stable diagnostic results verified.")
