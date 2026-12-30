"""Fresh dual-service histories. Both service paths are correct for different queries."""

from blind import events as previous_events

PROMPTS = (
    "Who is on call for the upstream {} component used by {}?",
    "Whom should we contact for the {} dependency of {}?",
    "Who maintains the system behind {} for {}?",
    "Which owner handles {} for the gateway behind {}?",
    "Who can help with {} on the underlying platform for {}?",
)


def events(projects, split, day):
    docs, links, retired, old = previous_events([p[:7] for p in projects], split, day)
    probes = [p for p in old if p[1] not in ("dependency", "absence")]
    for i, project in enumerate(projects):
        name, first = project[0], project[2]
        second, contact, left, alias_l, right, alias_r = project[7:]
        p = name + "/"
        if day == 1:
            for route, service, area, other in (
                ("route", first, left, "manual"),
                ("manual", second, right, "route"),
            ):
                docs[p + route]["content"] = f"{name} routes jobs through {service}."
                scope = p + route + "_scope"
                docs[scope] = {
                    "content": f"{name} {area} subsystem.",
                    "type": "Context",
                    "importance": 0.55,
                }
                links.append((p + route, scope, "PART_OF"))
                # The two components interact in the second half of the histories.
                if i >= 5:
                    links.append((p + other, scope))
            docs[p + "print"]["content"] = (
                f"{contact} is the on-call engineer for {second}."
            )
        current = "old" if day < 30 else "new" if day == 30 else "withdrawal"
        for route, responder, literal, alias in (
            ("route", current, left, alias_l),
            ("manual", "print", right, alias_r),
        ):
            for kind, word in (("literal", literal), ("paraphrase", alias)):
                probes.append(
                    (
                        name,
                        kind,
                        PROMPTS[i % len(PROMPTS)].format(word, name),
                        [p + route, p + responder, p + route + "_scope"],
                    )
                )
        probes.append(
            (
                name,
                "ambiguous",
                f"Who is on call for the upstream system used by {name}?",
                [],
            )
        )
        probes.append(
            (
                name,
                "second_contact",
                f"Who handles escalations for {second}?",
                [p + "print"],
            )
        )
    return docs, links, retired, probes
