"""Original probes, with no imported benchmark data. Labels refer to parent memories."""

CUTOFF = "2024-06-01T00:00:00+00:00"
DOCS = {
    "opal": "Project Opal uses the linked Beacon deployment playbook.",
    "beacon": "Beacon release approval belongs to Ada Chen.",
    "ada": "Ada Chen prefers email for incident notifications.",
    "alex1": "Alex Wu maintains the Opal mobile application.",
    "alex2": "Alex Lim maintains the Pebble mobile application.",
    "old": "Opal deployment region was Madrid, identifier TKT-100.",
    "new": "Opal deployment region is now Oslo, identifier TKT-1000.",
    "access": "Beacon administrators use security keys for account access.",
    "backup": "The monthly backup runs on the first Friday.",
    "blue": "The design team chose blue navigation icons.",
    "tea": "Morgan orders green tea at the station.",
    "budget": "Pebble renewal budget is 430 euros.",
    "lang": "Für Zürich lautet die Prüfnummer ZK-922.",
    "han": "上海 项目 部署 时间 星期五",
    "hub": "Platform engineering project handbook.",
    "foreign": "Other workspace Opal deployment region Paris. Private code JET999.",
}
EDGES = [
    ("opal", "beacon", "PART_OF"),
    ("beacon", "ada", "RELATES_TO"),
    ("opal", "foreign", "RELATES_TO"),
    ("opal", "old", "RELATES_TO"),
    ("old", "new", "INVALIDATED_BY"),
] + [
    (k, "hub", "RELATES_TO")
    for k in ("opal", "blue", "tea", "budget", "access", "backup")
]
QUERIES = [
    (
        "linked",
        "Who approves releases via the playbook that Opal uses?",
        ["opal", "beacon"],
    ),
    (
        "linked",
        "Which contact method does the linked Beacon release approver prefer?",
        ["beacon", "ada"],
    ),
    (
        "linked",
        "Which notification channel does Opal use through the playbook approver?",
        ["opal", "beacon", "ada"],
    ),
    (
        "linked",
        "Which authentication device is needed using Opal's linked playbook?",
        ["opal", "access"],
    ),
    ("entity", "Which app does Alex Wu maintain?", ["alex1"]),
    ("entity", "Who maintains the Pebble mobile app?", ["alex2"]),
    ("entity", "Prüfnummer Zürich", ["lang"]),
    ("entity", "上海 项目 部署 时间", ["han"]),
    ("current", "Where is Opal deployed now?", ["new"]),
    ("current", "What region is associated with TKT-1000?", ["new"]),
    ("paraphrase", "How does Ada like to be alerted about an outage?", ["ada"]),
    ("paraphrase", "What beverage does Morgan buy?", ["tea"]),
    ("paraphrase", "When is the monthly data copy made?", ["backup"]),
    ("paraphrase", "What color are the menu symbols?", ["blue"]),
    ("paraphrase", "How much can we spend to renew Pebble?", ["budget"]),
    (
        "paraphrase",
        "What is required to sign into an administrator account on Beacon?",
        ["access"],
    ),
    ("negative", "What is the Opal deployment password?", []),
    ("negative", "How many siblings does Alex Lim have?", []),
    ("negative", "Who owns the Madrid office lease?", []),
    ("negative", "How much did Morgan pay for coffee?", []),
    ("negative", "Where is the JET999 code kept?", []),
    ("negative", "Which version of Ruby runs on Iris?", []),
    ("negative", "What is the date of the company picnic?", []),
    ("negative", "What is the warranty on the printer?", []),
]
DATES = {k: f"2024-{1+i//5:02d}-{1+i%5:02d}T00:00:00+00:00" for i, k in enumerate(DOCS)}
