"""Deterministic synthetic fixture for the MEMORY_AUTO_SUMMARIZE on/off A/B.

100 long "gold" memories (25 invented projects x 4 topic domains), each 600-1500
chars so the server's soft limit (500) triggers summarization. Each carries one
gold fact with a rare identifier, placed early / middle / late. Every memory also
contains decoy specifics so a 300-char summary has to choose what to keep.
75 distractors: 50 short (never summarized) + 25 long (summarized in arm B).
Queries: one identifier query (rare token only) and one paraphrase query (no
rare token, no gold value) per gold memory. All content is synthetic.
"""
import hashlib
import json
import random
import sys

SEED = 20261123
rng = random.Random(SEED)

ADJ = ["copper", "silent", "amber", "granite", "velvet", "hollow", "crimson", "frost", "lunar", "rapid",
       "golden", "misty", "iron", "coral", "willow", "cobalt", "ember", "pale", "north", "quiet",
       "ivory", "rust", "saffron", "slate", "tidal"]
NOUN = ["heron", "lantern", "falcon", "orchard", "beacon", "harbor", "quarry", "meadow", "anchor", "summit",
        "kestrel", "ferry", "thicket", "glacier", "comet", "badger", "canyon", "marsh", "spindle", "otter",
        "furnace", "lagoon", "pylon", "sparrow", "trellis"]
PROJECTS = [f"{a.capitalize()} {n.capitalize()}" for a, n in zip(ADJ, NOUN)]
PEOPLE = ["Priya Raman", "Tomasz Wilk", "Ines Okafor", "Mateo Lindqvist", "Hana Sato", "Dmitri Volkov",
          "Amara Nwosu", "Lucas Brennan", "Yara Haddad", "Felix Moreau", "Sun-hee Park", "Omar Castillo",
          "Greta Holm", "Ravi Menon", "Chloe Dubois", "Kwame Asante"]
VENDORS = ["Northwind Telemetry", "Bluepeak Hosting", "Quartzline Payments", "Helio Mail", "Stratus Ledger",
           "Pinecrest Analytics", "Arclight CDN", "Tessera Search"]
CITIES = ["Lisbon", "Tallinn", "Ljubljana", "Porto", "Gdansk", "Valencia", "Bergen", "Krakow", "Bologna", "Ghent"]
COLORS = ["teal", "burnt orange", "plum", "forest green", "mustard yellow", "indigo", "terracotta", "magenta"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

# domain: (topic label, gold-fact template, paraphrase template, value generator,
#          context sentences, decoy templates)
DOMAINS = {
    "rollback": (
        "release rollback policy",
        "Per change ticket {ident}, a release of {P} is rolled back automatically after {v} consecutive failed health probes.",
        "How many failing readiness checks in a row make {P} revert a deploy?",
        lambda: str(rng.choice([2, 3, 4, 5, 6, 7])),
        ["The group walked through the last two deploys and agreed the canary stage was too short.",
         "Several people wanted the pipeline dashboard to show the previous build next to the current one.",
         "There was a long debate about whether staging should mirror production traffic or a sample of it.",
         "Release notes will be drafted by whoever merges the final pull request of the week.",
         "The team also discussed freezing deploys during the quarterly finance close."],
        ["Canary traffic was raised to {d} percent for the first ten minutes.",
         "Build artifacts are now kept for {d} days instead of the previous default.",
         "The pipeline timeout was increased to {d} minutes after the image grew."]),
    "replica": (
        "database replication alerting",
        "Following incident {ident}, the read-replica lag alarm for {P} fires once replication delay exceeds {v} seconds.",
        "At what replication delay does {P} alert on its secondary database?",
        lambda: str(rng.choice([15, 20, 30, 45, 60, 90, 120])),
        ["The primary database was resized last month and connection counts have been stable since.",
         "Vacuum jobs are scheduled overnight to avoid contention with the reporting queries.",
         "The group agreed that schema migrations need a written rollback plan before approval.",
         "Backups are verified weekly by restoring into a scratch environment.",
         "Some reporting dashboards will move to the warehouse to reduce load on the primary."],
        ["The connection pool was capped at {d} connections per worker.",
         "Nightly backups now take about {d} minutes to complete.",
         "Slow-query logging threshold was set to {d} milliseconds."]),
    "pager": (
        "on-call ownership",
        "Under rota entry {ident}, {v} owns the pager for weekend incidents on {P}.",
        "Who gets paged on Saturdays and Sundays when something breaks in {P}?",
        lambda: rng.choice(PEOPLE),
        ["The handover checklist was rewritten so the outgoing engineer lists open alerts.",
         "Escalation goes to the engineering manager if the first responder does not acknowledge.",
         "The team wants fewer noisy alerts and will review alert volume every sprint.",
         "Holiday coverage will be planned at least a month in advance.",
         "Incident reviews remain blameless and are shared with the whole department."],
        ["Weekday primary coverage rotates every {d} days.",
         "Acknowledgement target for critical alerts is {d} minutes.",
         "Last quarter the rotation handled {d} incidents in total."]),
    "vendor": (
        "supplier contract",
        "Procurement record {ident} notes that {P}'s contract with {v} renews automatically on {m} {day}.",
        "When does the supplier agreement for {P} come up for renewal, and with which company?",
        lambda: rng.choice(VENDORS),
        ["Finance asked for a comparison of at least two alternatives before any renewal.",
         "Legal reviewed the data processing addendum and requested minor wording changes.",
         "The account manager offered a discount for a multi-year commitment.",
         "Usage has grown steadily and the current tier is close to its limit.",
         "Support response times were acceptable but not great during the last outage."],
        ["The current tier includes {d} thousand requests per month.",
         "Support tickets are answered within {d} hours on average.",
         "The quote for the next tier was {d} percent higher."]),
    "rotation": (
        "credential rotation",
        "Security finding {ident} requires that {P} rotates its service API keys every {v} days.",
        "How often are the service credentials for {P} replaced?",
        lambda: str(rng.choice([7, 14, 30, 45, 60, 90])),
        ["Secrets were moved out of environment files and into the managed vault.",
         "Access reviews happen at the end of each quarter with the team leads.",
         "The group agreed to remove shared admin accounts entirely.",
         "Audit logs are forwarded to the central security account.",
         "New engineers get read-only access until their first review."],
        ["The vault audit log is retained for {d} months.",
         "There are currently {d} service accounts in use.",
         "Session tokens expire after {d} hours of inactivity."]),
    "color": (
        "visual design decision",
        "Design review {ident} settled that the primary call-to-action button in {P} uses {v}.",
        "What colour did {P} choose for its main action button?",
        lambda: rng.choice(COLORS),
        ["The design system will get a dark mode variant later in the year.",
         "Usability testing showed people missed the secondary navigation links.",
         "Icons will be redrawn at a consistent stroke width.",
         "The marketing site and the product app should feel related but not identical.",
         "Accessibility contrast checks are now part of every design review."],
        ["Body text size was raised to {d} pixels on mobile.",
         "The grid uses {d} columns on wide screens.",
         "Corner radius on cards was set to {d} pixels."]),
    "offsite": (
        "team offsite planning",
        "Travel request {ident} confirms the {P} team offsite will take place in {v}.",
        "In which city will the {P} group gather for its in-person team event?",
        lambda: rng.choice(CITIES),
        ["People asked for at least one afternoon without scheduled sessions.",
         "The agenda will include a planning session for the next two quarters.",
         "Remote colleagues will get a stipend to cover travel costs.",
         "The team prefers train travel where the journey is under six hours.",
         "A short retrospective will close the final day."],
        ["The budget allows roughly {d} euros per person.",
         "The event is planned for {d} days in total.",
         "About {d} people have confirmed attendance so far."]),
    "latency": (
        "search performance budget",
        "Performance budget {ident} sets {P}'s 95th percentile search latency target at {v} milliseconds.",
        "What response-time goal does {P} have for lookups at the 95th percentile?",
        lambda: str(rng.choice([80, 120, 150, 200, 250, 300, 400])),
        ["The search index was rebuilt after the schema change last sprint.",
         "Caching popular queries reduced load noticeably during peak hours.",
         "The team will add tracing to the slowest endpoints first.",
         "Load tests run every night against a copy of production data.",
         "Autocomplete requests are handled by a separate lightweight service."],
        ["Peak traffic reached {d} requests per second last week.",
         "The cache hit rate is currently around {d} percent.",
         "The index holds roughly {d} million documents."]),
    "retention": (
        "log retention policy",
        "Compliance note {ident} states that {P} keeps application logs for {v} days before deletion.",
        "How long does {P} hold on to its log records before they are purged?",
        lambda: str(rng.choice([14, 30, 60, 90, 180, 365])),
        ["Personal data must be masked before logs leave the application servers.",
         "The team will review which debug logs are still useful.",
         "Storage costs for logs grew faster than expected this year.",
         "Requests for log exports must go through the data protection officer.",
         "Structured logging is now required for all new services."],
        ["Daily log volume is about {d} gigabytes.",
         "There are {d} services still writing unstructured logs.",
         "Metrics are kept at full resolution for {d} days."]),
    "testing": (
        "browser test scheduling",
        "QA decision {ident}: {P}'s browser end-to-end tests must run on {v} parallel workers at most because of port collisions.",
        "What is the maximum concurrency for {P}'s UI end-to-end suite and why?",
        lambda: str(rng.choice([1, 2, 3, 4])),
        ["Flaky tests are quarantined and tracked on a shared board.",
         "The team will record videos of failing runs to speed up debugging.",
         "Unit test coverage is reported but not enforced as a gate.",
         "Test data is reset before every run using fixture snapshots.",
         "A smoke suite runs on every pull request; the full suite runs nightly."],
        ["The full suite currently takes {d} minutes.",
         "There are about {d} end-to-end scenarios in total.",
         "The flaky test board lists {d} open items."]),
}
DOMAIN_KEYS = list(DOMAINS)
LETTERS = "BCDFGHJKLMNPQRSTVWXZ"


def ident():
    while True:
        tok = "".join(rng.choice(LETTERS) for _ in range(3)) + "-" + str(rng.randint(1000, 9999))
        if tok not in USED:
            USED.add(tok)
            return tok


USED = set()


def body(P, dom, gold_sentence, position):
    label, _, _, _, ctx, decoys = DOMAINS[dom]
    opening = f"{P} {label} notes from the {rng.choice(WEEKDAYS)} sync."
    ctx = ctx[:]
    rng.shuffle(ctx)
    n_ctx = rng.randint(3, 5)
    parts = ctx[:n_ctx] + [d.format(d=rng.randint(3, 95)) for d in decoys]
    rng.shuffle(parts)
    if gold_sentence:
        if position == "early":
            parts.insert(0, gold_sentence)
        elif position == "middle":
            parts.insert(len(parts) // 2, gold_sentence)
        else:
            parts.append(gold_sentence)
    closing = f"Action items were assigned to {rng.choice(PEOPLE)} and {rng.choice(PEOPLE)}; follow-up next week."
    if position == "late" and gold_sentence:
        return " ".join([opening] + parts[:-1] + [closing, parts[-1]])
    return " ".join([opening] + parts + [closing])


def build():
    docs, queries = [], []
    positions = ["early", "middle", "late"]
    gi = 0
    for pi, P in enumerate(PROJECTS):
        doms = rng.sample(DOMAIN_KEYS, 5)
        for dom in doms[:4]:
            label, gold_t, para_t, valgen, _, _ = DOMAINS[dom]
            tok, v = ident(), valgen()
            m, day = rng.choice(MONTHS), rng.randint(1, 28)
            gold = gold_t.format(ident=tok, P=P, v=v, m=m, day=day)
            pos = positions[gi % 3]
            text = body(P, dom, gold, pos)
            # pad with an extra context sentence if under 600 chars
            while len(text) < 600:
                text += " " + rng.choice(DOMAINS[dom][4])
            assert 500 < len(text) <= 2000, len(text)
            did = f"gold-{gi:03d}"
            answer = v if dom != "vendor" else v
            docs.append({"id": did, "kind": "gold", "project": P, "domain": dom, "position": pos,
                         "identifier": tok, "answer": answer, "gold_sentence": gold, "content": text,
                         "gold_offset": text.index(gold)})
            queries.append({"id": f"id-{gi:03d}", "kind": "identifier", "text": tok, "expected": did})
            queries.append({"id": f"para-{gi:03d}", "kind": "paraphrase", "text": para_t.format(P=P), "expected": did})
            gi += 1
        # long distractor on the 5th (unused) domain, same project, no gold fact
        text = body(P, doms[4], None, "middle")
        while len(text) < 600:
            text += " " + rng.choice(DOMAINS[doms[4]][4])
        docs.append({"id": f"dlong-{pi:02d}", "kind": "distractor_long", "project": P, "domain": doms[4], "content": text})
        for k in range(2):
            short = (f"{P} standup {k + 1}: {rng.choice(PEOPLE)} is out {rng.choice(WEEKDAYS)}; "
                     f"retro moved; {rng.choice(DOMAINS[rng.choice(DOMAIN_KEYS)][4]).lower()}")
            assert len(short) <= 400
            docs.append({"id": f"dshort-{pi:02d}-{k}", "kind": "distractor_short", "project": P, "content": short})
    return docs, queries


if __name__ == "__main__":
    docs, queries = build()
    blob = json.dumps({"documents": docs, "queries": queries}, sort_keys=True, ensure_ascii=False)
    out = {"seed": SEED, "fixture_sha256": hashlib.sha256(blob.encode()).hexdigest(),
           "documents": docs, "queries": queries}
    with open(sys.argv[1], "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    lens = [len(d["content"]) for d in docs if d["kind"] == "gold"]
    print(json.dumps({"docs": len(docs), "gold": len(lens), "queries": len(queries),
                      "gold_len_min": min(lens), "gold_len_max": max(lens),
                      "gold_len_mean": round(sum(lens) / len(lens)),
                      "long_total": sum(1 for d in docs if len(d["content"]) > 500),
                      "sha": out["fixture_sha256"]}))
