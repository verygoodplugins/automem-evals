"""Fresh wording, a competing link and harder direct people queries for the frozen policy."""

from pilot import history

QUESTIONS = (
    "Who handles the upstream integration for {}?",
    "Which team is on call for the dependency that powers {}?",
    "Who looks after the system {} depends on?",
    "If {} goes down, whose pager should ring?",
    "Who runs the service that {} relies on?",
)
ROUTES = (
    "{} is served by {}.",
    "{} is backed by {}.",
    "For {}, all jobs run via {}.",
    "The engine under {} is {}.",
    "{} forwards its requests to {}.",
)


def events(projects, split, day):
    docs, links, retired, probes = {}, [], [], []
    for i, project in enumerate(projects):
        name, topic, service, old, new, _, _ = project
        prefix = name + "/"
        fresh, edges, expired, questions = history(project, "holdout", day)
        if day == 1:
            fresh[prefix + "route"]["content"] = ROUTES[i % 5].format(name, service)
            fresh[prefix + "old"]["content"] = (
                f"{old} is the on-call engineer for {service}."
            )
            fresh[prefix + "lead"] = {
                "content": f"The person behind the {name} launch is editor number {i + 1}.",
                "importance": 0.65,
                "type": "Context",
            }
            fresh[prefix + "manual"] = {
                "content": f"{name} uses a paper manual for staff training.",
                "importance": 0.48,
                "type": "Context",
            }
            fresh[prefix + "print"] = {
                "content": f"The printed {topic} handbook costs five credits.",
                "importance": 0.45,
                "type": "Context",
            }
            edges.append((prefix + "manual", prefix + "print"))
        if day == 30:
            fresh[prefix + "new"]["content"] = (
                f"Responsibility for {service} now rests with {new}."
            )
        if day == 90:
            fresh[prefix + "withdrawal"]["content"] = (
                f"The on-call post for {service} is vacant."
            )
        docs.update(fresh)
        links.extend(edges)
        retired.extend(expired)
        for project_id, kind, text, expected in questions:
            if kind in ("dependency", "absence"):
                text = QUESTIONS[i % len(QUESTIONS)].format(name)
            probes.append((project_id, kind, text, expected))
        probes.append(
            (name, "launch", f"Who is behind the {name} launch?", [prefix + "lead"])
        )
        probes.append(
            (
                name,
                "contact",
                f"Who is responsible for {service}?",
                [
                    prefix
                    + ("old" if day < 30 else "new" if day == 30 else "withdrawal")
                ],
            )
        )
    return docs, links, retired, probes
